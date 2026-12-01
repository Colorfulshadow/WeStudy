// 上传队列：分片、并发、暂停、续传、撤销本批。
// 队列持有浏览器里的 File 对象，只在内存中；刷新页面后队列消失，
// 靠服务器上“未完成上传”的记录加上用户重新拖入同一文件来续传。
import { defineStore } from 'pinia'
import { computed, markRaw, reactive, shallowRef } from 'vue'

import { ApiError, errorMessage } from '@/api/client'
import {
  addDocument,
  completeUpload,
  createLessons,
  deleteLesson,
  findUnfinished,
  keys,
  putChunk,
  queryClient,
  removeDocument,
  type UploadState,
} from '@/api/queries'
import { isPdf, isVideo } from '@/lib/files'
import { sha256Hex } from '@/lib/sha256'
import { toast } from '@/ui/toaster'

const LANES = 3 // 同时传几片
const MAX_ATTEMPTS = 5

export interface UploadItem {
  uploadId: number
  batchId: string
  courseId: number | null
  /** 视频成为课时，PDF 成为资料：两个里有一个 */
  lessonId: number | null
  documentId: number | null
  title: string
  file: File
  state: UploadState
  sentBytes: number
  status: 'queued' | 'uploading' | 'done' | 'failed'
  error: string
}

/** 上传面板里的一行 */
export interface NewLesson {
  file: File
  title: string
  titleEdited: boolean
  titleWeak: boolean
  seq: number | null
}

/** 等上传面板处理的一批文件 */
export interface PendingFiles {
  /** 视频 */
  files: File[]
  /** PDF */
  documents: File[]
  /** 拖进来的是一个文件夹时它的名字 */
  folder: string
  /** 从课程页进来时已经知道放到哪门课 */
  courseId: number | null
}

function fingerprint(file: File) {
  return { filename: file.name, size: file.size, mtime_ms: file.lastModified }
}

function chunkLength(state: UploadState, index: number): number {
  return Math.min(state.chunk_size, state.size - index * state.chunk_size)
}

function sleep(ms: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    const timer = window.setTimeout(resolve, ms)
    signal.addEventListener(
      'abort',
      () => {
        window.clearTimeout(timer)
        reject(new DOMException('Aborted', 'AbortError'))
      },
      { once: true },
    )
  })
}

export const useUploadsStore = defineStore('uploads', () => {
  const items = reactive<UploadItem[]>([])
  const paused = shallowRef(false)
  /** 网络断了，正在等它恢复 */
  const waitingNetwork = shallowRef(false)
  const pending = shallowRef<PendingFiles | null>(null)

  // ---------- 给托盘看的数字 ----------

  const total = computed(() => items.length)
  const doneCount = computed(() => items.filter((item) => item.status === 'done').length)
  const active = computed(() => items.some((item) => item.status === 'queued' || item.status === 'uploading'))
  const totalBytes = computed(() => items.reduce((sum, item) => sum + item.file.size, 0))
  const sentBytes = computed(() => items.reduce((sum, item) => sum + item.sentBytes, 0))
  /** 最近的上传速度（字节 / 秒），用来估计剩余时间 */
  const speed = shallowRef(0)
  let speedWindow: { at: number; bytes: number }[] = []

  function noteProgress() {
    const now = performance.now()
    speedWindow.push({ at: now, bytes: sentBytes.value })
    speedWindow = speedWindow.filter((sample) => now - sample.at < 15_000)
    const first = speedWindow[0]!
    const seconds = (now - first.at) / 1000
    if (seconds > 1) speed.value = Math.max(0, (sentBytes.value - first.bytes) / seconds)
  }

  const remainingSeconds = computed(() =>
    speed.value > 0 ? Math.ceil((totalBytes.value - sentBytes.value) / speed.value) : null,
  )
  /** 最近一批（托盘上的“撤销本批”针对它） */
  const currentBatch = computed(() => items.at(-1)?.batchId ?? '')

  // ---------- 传一个文件 ----------

  let controller: AbortController | null = null
  let running = false

  async function sendChunk(item: UploadItem, index: number, signal: AbortSignal) {
    const start = index * item.state.chunk_size
    const data = await item.file.slice(start, start + chunkLength(item.state, index)).arrayBuffer()
    const digest = await sha256Hex(data)
    for (let attempt = 1; ; attempt++) {
      try {
        await putChunk(item.uploadId, index, data, digest, signal)
        waitingNetwork.value = false
        return
      } catch (error) {
        if (signal.aborted) throw error
        const network = error instanceof ApiError && error.status === 0
        const transient =
          network ||
          (error instanceof ApiError &&
            (error.status >= 500 || error.status === 429 || error.code === 'chunk_checksum_mismatch'))
        if (!transient) throw error
        if (network && attempt >= MAX_ATTEMPTS) {
          // 网络断了：不算失败，等网络回来接着传
          waitingNetwork.value = true
          attempt = 0
          await sleep(5000, signal)
          continue
        }
        if (attempt >= MAX_ATTEMPTS) throw error
        await sleep(Math.min(15_000, 500 * 2 ** (attempt - 1)) + Math.random() * 250, signal)
      }
    }
  }

  /** 续传前先核对：服务器上已有的每一片，和手里这个文件的对应部分是不是同一份内容。 */
  async function verifyReceived(item: UploadItem, signal: AbortSignal) {
    for (const [position, index] of item.state.received.entries()) {
      signal.throwIfAborted()
      const start = index * item.state.chunk_size
      const data = await item.file.slice(start, start + chunkLength(item.state, index)).arrayBuffer()
      if ((await sha256Hex(data)) !== item.state.hashes[position]) {
        throw new ApiError(409, 'different_file', '这个文件和之前传到一半的不是同一个')
      }
    }
  }

  async function uploadOne(item: UploadItem, signal: AbortSignal) {
    item.status = 'uploading'
    item.error = ''
    await verifyReceived(item, signal)
    const received = new Set(item.state.received)
    item.sentBytes = item.state.received.reduce((sum, index) => sum + chunkLength(item.state, index), 0)
    const waiting: number[] = []
    for (let index = 0; index < item.state.total_chunks; index++) if (!received.has(index)) waiting.push(index)

    let next = 0
    let failure: unknown = null
    const lane = async () => {
      while (failure === null && next < waiting.length) {
        const index = waiting[next++]!
        try {
          await sendChunk(item, index, signal)
          item.state.received.push(index)
          item.sentBytes += chunkLength(item.state, index)
          noteProgress()
        } catch (error) {
          failure ??= error
        }
      }
    }
    await Promise.all(Array.from({ length: Math.min(LANES, waiting.length) }, lane))
    if (failure !== null) throw failure
    await completeUpload(item.uploadId)
    item.status = 'done'
    item.sentBytes = item.file.size
    void queryClient.invalidateQueries({ queryKey: keys.courses })
  }

  async function pump() {
    if (running) return
    running = true
    try {
      for (;;) {
        if (paused.value) return
        const item = items.find((candidate) => candidate.status === 'queued')
        if (!item) return
        controller = new AbortController()
        try {
          await uploadOne(item, controller.signal)
        } catch (error) {
          if (controller.signal.aborted) {
            // 暂停或撤销：没撤销的回到队列，下次从断点继续
            if (items.includes(item)) item.status = 'queued'
            continue
          }
          item.status = 'failed'
          item.error = errorMessage(error)
        }
      }
    } finally {
      running = false
      controller = null
      waitingNetwork.value = false
    }
  }

  // ---------- 入口 ----------

  function enqueue(entry: Omit<UploadItem, 'sentBytes' | 'status' | 'error'>) {
    items.push({ ...entry, file: markRaw(entry.file), sentBytes: 0, status: 'queued', error: '' })
  }

  /** 用户选了或拖进来一批文件：认得出是没传完的就直接续传，其余的交给上传面板。 */
  async function offer(files: File[], options: { folder?: string; courseId?: number | null } = {}) {
    const wanted = files.filter((file) => isVideo(file) || isPdf(file))
    if (!wanted.length) {
      toast('没有可以上传的视频或 PDF')
      return
    }
    // 已经在队列里的同一个文件不重复加
    const fresh = wanted.filter(
      (file) =>
        !items.some(
          (item) =>
            item.status !== 'done' &&
            item.file.name === file.name &&
            item.file.size === file.size &&
            item.file.lastModified === file.lastModified,
        ),
    )
    let matches: Awaited<ReturnType<typeof findUnfinished>> = []
    try {
      matches = fresh.length ? await findUnfinished(fresh.map(fingerprint)) : []
    } catch (error) {
      toast(errorMessage(error))
      return
    }
    const resumed = new Set<File>()
    const batchId = crypto.randomUUID?.() ?? `${Date.now()}`
    for (const match of matches) {
      const file = fresh[match.index]!
      resumed.add(file)
      enqueue({
        uploadId: match.upload.id,
        batchId,
        courseId: match.course_id ?? null,
        lessonId: match.lesson_id ?? null,
        documentId: match.document_id ?? null,
        title: match.title,
        file,
        state: match.upload,
      })
    }
    if (resumed.size) {
      toast(`继续上传 ${resumed.size} 个没传完的${[...resumed].every(isVideo) ? '视频' : '文件'}`)
      void pump()
    }
    const rest = fresh.filter((file) => !resumed.has(file))
    const videos = rest.filter(isVideo)
    const documents = rest.filter((file) => !isVideo(file))
    if (!videos.length && documents.length && options.courseId != null) {
      // 只有 PDF、也知道放到哪门课：一步完成，不弹面板
      try {
        await addDocuments(options.courseId, documents, batchId)
      } catch (error) {
        toast(errorMessage(error))
      }
      return
    }
    if (rest.length) {
      pending.value = { files: videos, documents, folder: options.folder ?? '', courseId: options.courseId ?? null }
    }
  }

  /** PDF 成为这门课的资料：建好记录就开始传，传完自动解析。 */
  async function addDocuments(courseId: number, files: File[], batchId: string) {
    for (const file of files) {
      const created = await addDocument(courseId, { file: fingerprint(file) })
      enqueue({
        uploadId: created.upload!.id,
        batchId,
        courseId,
        lessonId: null,
        documentId: created.document.id,
        title: created.document.title,
        file,
        state: created.upload!,
      })
    }
    void queryClient.invalidateQueries({ queryKey: keys.courses })
    void pump()
  }

  /** 上传面板点了“开始上传”。 */
  async function start(courseId: number, lessons: NewLesson[], documents: File[] = []) {
    const batchId = crypto.randomUUID?.() ?? `${Date.now()}`
    if (lessons.length) {
      const created = await createLessons(courseId, {
        batch_id: batchId,
        items: lessons.map((lesson) => ({
          title: lesson.title,
          title_edited: lesson.titleEdited,
          title_weak: lesson.titleWeak,
          seq: lesson.seq,
          file: fingerprint(lesson.file),
        })),
      })
      created.forEach((entry, index) => {
        enqueue({
          uploadId: entry.upload.id,
          batchId,
          courseId,
          lessonId: entry.lesson_id,
          documentId: null,
          title: entry.title,
          file: lessons[index]!.file,
          state: entry.upload,
        })
      })
    }
    await addDocuments(courseId, documents, batchId)
    pending.value = null
    void queryClient.invalidateQueries({ queryKey: keys.courses })
    void pump()
  }

  function pause() {
    paused.value = true
    controller?.abort()
  }

  function resume() {
    paused.value = false
    void pump()
  }

  function retry(item: UploadItem) {
    item.status = 'queued'
    item.error = ''
    void pump()
  }

  /** 撤销本批：删掉这一批建出来的课时和资料（传完的也删）。 */
  async function undoBatch(batchId: string) {
    const batch = items.filter((item) => item.batchId === batchId)
    for (const item of batch) items.splice(items.indexOf(item), 1)
    controller?.abort()
    const lessons = batch.filter((item) => item.lessonId !== null)
    const documents = batch.filter((item) => item.documentId !== null && item.courseId !== null)
    const results = await Promise.allSettled([
      ...lessons.map((item) => deleteLesson(item.lessonId!)),
      ...documents.map((item) => removeDocument(item.courseId!, item.documentId!)),
    ])
    await queryClient.invalidateQueries({ queryKey: keys.courses })
    const failed = results.filter((result) => result.status === 'rejected').length
    const removed = [
      lessons.length ? `${lessons.length} 个课时` : '',
      documents.length ? `${documents.length} 份资料` : '',
    ].filter(Boolean)
    toast(failed ? `有 ${failed} 个没删掉，请到课程页删除` : `已撤销，删除了 ${removed.join('、')}`)
    void pump()
  }

  /** 全部传完后收起托盘。 */
  function dismiss() {
    if (!active.value) items.splice(0, items.length)
  }

  /** 退出登录：停掉上传，清空队列。 */
  function reset() {
    controller?.abort()
    items.splice(0, items.length)
    pending.value = null
    paused.value = false
  }

  return {
    items,
    paused,
    waitingNetwork,
    pending,
    total,
    doneCount,
    active,
    totalBytes,
    sentBytes,
    remainingSeconds,
    currentBatch,
    offer,
    start,
    pause,
    resume,
    retry,
    undoBatch,
    dismiss,
    reset,
  }
})
