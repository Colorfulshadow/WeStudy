// 选文件、从拖放里取文件（包括整个文件夹）。

const VIDEO = /\.(mp4|m4v|mov|mkv|webm|avi|flv|ts|mts|m2ts|wmv)$/i
const PDF = /\.pdf$/i

export const isVideo = (file: File) => VIDEO.test(file.name) || file.type.startsWith('video/')
export const isPdf = (file: File) => PDF.test(file.name) || file.type === 'application/pdf'

export interface PickedFiles {
  files: File[]
  /** 拖进来的是一个文件夹时，它的名字（用来给新课程起名） */
  folder: string
}

/** 弹出系统的文件选择框：可以一次选多个视频和 PDF。 */
export function pickFiles(accept = 'video/*,.mkv,.flv,.ts,.mts,.m2ts,.wmv,.avi,application/pdf'): Promise<File[]> {
  return new Promise((resolve) => {
    const input = document.createElement('input')
    input.type = 'file'
    input.multiple = true
    input.accept = accept
    input.addEventListener('change', () => resolve([...(input.files ?? [])]), { once: true })
    input.addEventListener('cancel', () => resolve([]), { once: true })
    input.click()
  })
}

function entryFile(entry: FileSystemFileEntry): Promise<File> {
  return new Promise((resolve, reject) => entry.file(resolve, reject))
}

async function readDirectory(directory: FileSystemDirectoryEntry): Promise<FileSystemEntry[]> {
  const reader = directory.createReader()
  const entries: FileSystemEntry[] = []
  // readEntries 一次最多给 100 个，要读到空为止
  for (;;) {
    const batch = await new Promise<FileSystemEntry[]>((resolve, reject) => reader.readEntries(resolve, reject))
    if (!batch.length) return entries
    entries.push(...batch)
  }
}

async function walk(entry: FileSystemEntry, into: File[]): Promise<void> {
  if (entry.isFile) {
    into.push(await entryFile(entry as FileSystemFileEntry))
  } else if (entry.isDirectory) {
    for (const child of await readDirectory(entry as FileSystemDirectoryEntry)) await walk(child, into)
  }
}

/** 拖放：文件和文件夹混着拖也行，文件夹会一层层读进去。只留视频和 PDF。 */
export async function droppedFiles(transfer: DataTransfer): Promise<PickedFiles> {
  // webkitGetAsEntry 要在 drop 事件里同步取出来，之后 DataTransfer 就失效了
  const entries = [...transfer.items]
    .filter((item) => item.kind === 'file')
    .map((item) => item.webkitGetAsEntry?.() ?? null)
  const plain = [...transfer.files]
  const files: File[] = []
  if (entries.some((entry) => entry !== null)) {
    for (const entry of entries) if (entry) await walk(entry, files)
  } else {
    files.push(...plain)
  }
  const folders = entries.filter((entry) => entry?.isDirectory)
  return {
    files: files.filter((file) => isVideo(file) || isPdf(file)),
    folder: folders.length === 1 && entries.length === 1 ? folders[0]!.name : '',
  }
}
