// 所有查询的 key 和请求函数，集中在一处。
import { QueryClient, queryOptions } from '@tanstack/vue-query'

import { ApiError, api, unwrap } from './client'
import type { components } from './schema'

type Schemas = components['schemas']
export type Me = Schemas['Me']
export type Health = Schemas['Health']
export type CourseCard = Schemas['CourseCard']
export type CourseDetail = Schemas['CourseDetail']
export type LessonRow = Schemas['LessonRow']
export type LessonDetail = Schemas['LessonDetail']
export type LessonProgress = Schemas['LessonProgress']
export type UnitBrief = Schemas['UnitBrief']
export type UnitDetail = Schemas['UnitDetail']
export type UnitBody = Schemas['UnitBody']
export type PageRef = Schemas['PageRef']
export type ContinueCard = Schemas['ContinueCard']
export type PracticeState = Schemas['PracticeState']
export type AttemptOut = Schemas['AttemptOut']
export type SearchResults = Schemas['SearchResults']
export type Sentence = Schemas['Sentence']
export type AnswerMode = AttemptOut['mode']
export type SubjectOut = Schemas['SubjectOut']
export type UploadState = Schemas['UploadState']
export type ResumeMatch = Schemas['ResumeMatch']
export type LocalModelsOut = Schemas['LocalModelsOut']
export type LocalModelOut = Schemas['LocalModelOut']
export type MembersOut = Schemas['MembersOut']
export type CourseInviteOut = Schemas['CourseInviteOut']
export type InviteRow = Schemas['InviteRow']
export type UserRow = Schemas['UserRow']
export type NetworkOut = Schemas['NetworkOut']
export type DocumentRow = Schemas['DocumentRow']
export type PageHit = Schemas['PageHit']
export type QuestionOut = Schemas['QuestionOut']
export type MistakeOut = Schemas['MistakeOut']
export type MistakesOut = Schemas['MistakesOut']
export type MethodGroupOut = Schemas['MethodGroupOut']
export interface MistakeFilter {
  course?: number
  subject?: string
  mastered?: boolean
}
export type ModelSettings = Schemas['ModelSettings']
export type UsageOut = Schemas['UsageOut']
export type UsageRange = '7d' | '30d' | 'month'

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 10_000,
      // 没有权限、找不到这类错误重试也没用；连不上时由连接提示负责恢复
      retry: (count, error) => !(error instanceof ApiError) && count < 2,
      refetchOnWindowFocus: true,
    },
  },
})

export const keys = {
  health: ['health'] as const,
  invite: (token: string) => ['invite', token] as const,
  courses: ['courses'] as const,
  course: (id: number) => ['courses', id] as const,
  continue: ['continue'] as const,
  lesson: (id: number) => ['lessons', id] as const,
  transcript: (id: number) => ['lessons', id, 'transcript'] as const,
  unit: (id: number) => ['units', id] as const,
  practice: (id: number) => ['practice', id] as const,
  attempt: (id: number) => ['attempts', id] as const,
  search: (q: string) => ['search', q] as const,
  subjects: ['subjects'] as const,
  courseDocuments: (courseId: number) => ['courses', courseId, 'documents'] as const,
  myDocuments: ['documents'] as const,
  documentSearch: (courseId: number, q: string) => ['courses', courseId, 'documents', 'search', q] as const,
  mistakes: ['mistakes'] as const,
  mistakeList: (filter: MistakeFilter) => ['mistakes', 'list', filter] as const,
  mistakesDue: ['mistakes', 'due'] as const,
  localModels: ['local-models'] as const,
  members: (courseId: number) => ['courses', courseId, 'members'] as const,
  courseInvites: ['course-invites'] as const,
  adminInvites: ['admin', 'invites'] as const,
  adminUsers: ['admin', 'users'] as const,
  network: ['settings', 'network'] as const,
  modelSettings: ['settings', 'model'] as const,
  usage: (range: UsageRange) => ['usage', range] as const,
  questions: (unitId: number) => ['units', unitId, 'questions'] as const,
}

/** 上传或处理中的课时：数据每 3 秒刷新一次；没有就停。 */
const BUSY_POLL = 3000
/** 批改中的作答：每秒查一次，出结果就停。 */
const GRADING_POLL = 1000

function isBusy(row: LessonRow): boolean {
  return row.status === 'uploading' || row.status === 'processing'
}

// ---------- 账号 ----------

export const healthQuery = () =>
  queryOptions({
    queryKey: keys.health,
    queryFn: () => unwrap(api.GET('/api/health')),
    staleTime: 0,
  })

export const inviteQuery = (token: string) =>
  queryOptions({
    queryKey: keys.invite(token),
    queryFn: () => unwrap(api.GET('/api/invites/{token}', { params: { path: { token } } })),
    retry: false,
  })

// ---------- 课程 ----------

export const coursesQuery = () =>
  queryOptions({
    queryKey: keys.courses,
    queryFn: () => unwrap(api.GET('/api/courses')),
    refetchInterval: (query) => (query.state.data?.some((c) => c.busy_count > 0) ? BUSY_POLL : false),
  })

export const courseQuery = (id: number) =>
  queryOptions({
    queryKey: keys.course(id),
    queryFn: () => unwrap(api.GET('/api/courses/{course_id}', { params: { path: { course_id: id } } })),
    refetchInterval: (query) => (query.state.data?.lessons.some(isBusy) ? BUSY_POLL : false),
  })

export const continueQuery = () =>
  queryOptions({
    queryKey: keys.continue,
    queryFn: () => unwrap(api.GET('/api/me/continue')),
  })

export const searchQuery = (q: string) =>
  queryOptions({
    queryKey: keys.search(q),
    queryFn: ({ signal }) => unwrap(api.GET('/api/search', { params: { query: { q } }, signal })),
    enabled: q.length > 0,
    staleTime: 30_000,
  })

export function patchCourse(id: number, body: Schemas['CoursePatch']) {
  return unwrap(api.PATCH('/api/courses/{course_id}', { params: { path: { course_id: id } }, body }))
}

export function deleteCourse(id: number) {
  return unwrap(api.DELETE('/api/courses/{course_id}', { params: { path: { course_id: id } } }))
}

export function putLessonOrder(courseId: number, lessonIds: number[]) {
  return unwrap(
    api.PUT('/api/courses/{course_id}/lesson-order', {
      params: { path: { course_id: courseId } },
      body: { lesson_ids: lessonIds },
    }),
  )
}

// ---------- 课时 ----------

export const lessonQuery = (id: number) =>
  queryOptions({
    queryKey: keys.lesson(id),
    queryFn: () => unwrap(api.GET('/api/lessons/{lesson_id}', { params: { path: { lesson_id: id } } })),
    refetchInterval: (query) => {
      const lesson = query.state.data
      if (!lesson) return false
      if (isBusy(lesson.row)) return BUSY_POLL
      // 人在别的单元时，也要知道哪道题批改完了
      if (lesson.model_ready && lesson.units.some((unit) => unit.grading)) return GRADING_POLL * 2
      return false
    },
  })

export const transcriptQuery = (lessonId: number) =>
  queryOptions({
    queryKey: keys.transcript(lessonId),
    queryFn: () =>
      unwrap(api.GET('/api/lessons/{lesson_id}/transcript', { params: { path: { lesson_id: lessonId } } })),
    staleTime: 5 * 60_000,
  })

export const unitQuery = (id: number) =>
  queryOptions({
    queryKey: keys.unit(id),
    queryFn: () => unwrap(api.GET('/api/units/{unit_id}', { params: { path: { unit_id: id } } })),
    staleTime: 60_000,
  })

export function renameLesson(id: number, title: string) {
  return unwrap(api.PATCH('/api/lessons/{lesson_id}', { params: { path: { lesson_id: id } }, body: { title } }))
}

export function deleteLesson(id: number) {
  return unwrap(api.DELETE('/api/lessons/{lesson_id}', { params: { path: { lesson_id: id } } }))
}

/** 从头重新整理：新内容出来之前，旧单元照常能学。 */
export function reprepareLesson(id: number) {
  return unwrap(api.POST('/api/lessons/{lesson_id}/reprepare', { params: { path: { lesson_id: id } } }))
}

export function putProgress(lessonId: number, body: Schemas['ProgressIn']) {
  return unwrap(
    api.PUT('/api/lessons/{lesson_id}/progress', { params: { path: { lesson_id: lessonId } }, body }),
  )
}

export const videoUrl = (lessonId: number) => `/api/lessons/${lessonId}/video`
export const captionsUrl = (lessonId: number) => `/api/lessons/${lessonId}/captions.vtt`
export const frameUrl = (lessonId: number, ms: number) =>
  `/api/lessons/${lessonId}/frame?ms=${Math.max(0, Math.floor(ms))}`

// ---------- 练习 ----------

export const practiceQuery = (itemId: number) =>
  queryOptions({
    queryKey: keys.practice(itemId),
    queryFn: () => unwrap(api.GET('/api/practice/{item_id}', { params: { path: { item_id: itemId } } })),
    refetchInterval: (query) => {
      const state = query.state.data
      const waiting = state?.attempts.some((a) => a.status === 'grading' && !a.blocked)
      return waiting || state?.item.status === 'generating' ? GRADING_POLL : false
    },
  })

export function putDraft(itemId: number, body: Schemas['DraftIn']) {
  return unwrap(api.PUT('/api/practice/{item_id}/draft', { params: { path: { item_id: itemId } }, body }))
}

/** 不要这份草稿了（“再做一次”从空白开始）：写的和“接着改”的那次都清掉。 */
export function deleteDraft(itemId: number) {
  return unwrap(api.DELETE('/api/practice/{item_id}/draft', { params: { path: { item_id: itemId } } }))
}

/** 接着改：把这次作答放回草稿（文字、手写笔迹），返回草稿。 */
export function reviseAttempt(attemptId: number) {
  return unwrap(
    api.POST('/api/attempts/{attempt_id}/revise', { params: { path: { attempt_id: attemptId } } }),
  )
}

export function revealHint(itemId: number) {
  return unwrap(api.POST('/api/practice/{item_id}/hints', { params: { path: { item_id: itemId } } }))
}

export interface AnswerInput {
  mode: AnswerMode
  text: string
  /** 手写的笔迹：存在作答里，“接着改”时放回纸上 */
  strokes: string
  images: Blob[]
}

/** 提交作答。带图片，所以用表单而不是 JSON。 */
export async function submitAttempt(itemId: number, answer: AnswerInput): Promise<AttemptOut> {
  const form = new FormData()
  form.set('mode', answer.mode)
  form.set('text', answer.text)
  if (answer.mode === 'hand') form.set('strokes', answer.strokes)
  answer.images.forEach((image, index) => {
    const extension = image.type === 'image/png' ? 'png' : 'jpg'
    form.append('images', image, `page${index + 1}.${extension}`)
  })
  let response: Response
  try {
    response = await fetch(`/api/practice/${itemId}/attempts`, {
      method: 'POST',
      body: form,
      credentials: 'same-origin',
    })
  } catch {
    throw new ApiError(0, 'network', '连不上 WeStudy 服务')
  }
  const body = await response.json().catch(() => ({}))
  if (!response.ok) throw new ApiError(response.status, body.code ?? 'error', body.message ?? '出错了，请重试')
  return body as AttemptOut
}

export function regradeAttempt(attemptId: number) {
  return unwrap(
    api.POST('/api/attempts/{attempt_id}/regrade', { params: { path: { attempt_id: attemptId } } }),
  )
}

export function fetchSolution(itemId: number) {
  return unwrap(api.GET('/api/practice/{item_id}/solution', { params: { path: { item_id: itemId } } }))
}

// ---------- 随时提问 ----------

/** 我在这个单元问过的问题（从早到晚）；有还在想的就每秒查一次。 */
export const questionsQuery = (unitId: number) =>
  queryOptions({
    queryKey: keys.questions(unitId),
    queryFn: () => unwrap(api.GET('/api/units/{unit_id}/questions', { params: { path: { unit_id: unitId } } })),
    refetchInterval: (query) => (query.state.data?.some((q) => q.status === 'asking') ? GRADING_POLL : false),
  })

export function askQuestion(unitId: number, body: Schemas['QuestionIn']) {
  return unwrap(api.POST('/api/units/{unit_id}/questions', { params: { path: { unit_id: unitId } }, body }))
}

export function retryQuestion(questionId: number) {
  return unwrap(
    api.POST('/api/questions/{question_id}/retry', { params: { path: { question_id: questionId } } }),
  )
}

export function deleteQuestion(questionId: number) {
  return unwrap(api.DELETE('/api/questions/{question_id}', { params: { path: { question_id: questionId } } }))
}

/** 批改完自己决定：加进错题本 / 移出错题本。 */
export function markMistake(itemId: number, keep: boolean) {
  const params = { params: { path: { item_id: itemId } } }
  return unwrap(
    keep ? api.PUT('/api/practice/{item_id}/mistake', params) : api.DELETE('/api/practice/{item_id}/mistake', params),
  )
}

/** 这个单元还没有练习题：让模型照着单元内容出一道（还在出题时 status 是 generating）。 */
export function createUnitPractice(unitId: number) {
  return unwrap(api.POST('/api/units/{unit_id}/practice', { params: { path: { unit_id: unitId } } }))
}

/** 换一道同类题：返回新题（还在出题时 status 是 generating）。 */
export function createVariant(itemId: number) {
  return unwrap(api.POST('/api/practice/{item_id}/variants', { params: { path: { item_id: itemId } } }))
}

export const attemptImageUrl = (attemptId: number, index: number) =>
  `/api/attempts/${attemptId}/images/${index}`

/** 拍照作答“接着改”：把那次的几张照片取回来，可以去掉、再加 */
export async function fetchAttemptImages(attempt: AttemptOut): Promise<Blob[]> {
  const indexes = Array.from({ length: attempt.image_count }, (_, i) => i + 1)
  return Promise.all(
    indexes.map(async (index) => {
      let response: Response
      try {
        response = await fetch(attemptImageUrl(attempt.id, index), { credentials: 'same-origin' })
      } catch {
        throw new ApiError(0, 'network', '连不上 WeStudy 服务')
      }
      if (!response.ok) throw new ApiError(response.status, 'error', '上一次的照片取不回来')
      return response.blob()
    }),
  )
}

// ---------- 资料 ----------

const DOCUMENT_BUSY = new Set(['uploading', 'extracting', 'ocr'])

export const courseDocumentsQuery = (courseId: number) =>
  queryOptions({
    queryKey: keys.courseDocuments(courseId),
    queryFn: () =>
      unwrap(api.GET('/api/courses/{course_id}/documents', { params: { path: { course_id: courseId } } })),
    // 上传、解析、识别扫描页的时候每 3 秒看一次
    refetchInterval: (query) => (query.state.data?.some((d) => DOCUMENT_BUSY.has(d.status)) ? BUSY_POLL : false),
  })

/** 我上传过的资料（“从已上传的资料中选”）。 */
export const myDocumentsQuery = () =>
  queryOptions({
    queryKey: keys.myDocuments,
    queryFn: () => unwrap(api.GET('/api/documents')),
  })

export function addDocument(courseId: number, body: Schemas['NewDocumentIn']) {
  return unwrap(api.POST('/api/courses/{course_id}/documents', { params: { path: { course_id: courseId } }, body }))
}

export function removeDocument(courseId: number, documentId: number) {
  return unwrap(
    api.DELETE('/api/courses/{course_id}/documents/{document_id}', {
      params: { path: { course_id: courseId, document_id: documentId } },
    }),
  )
}

export function retryDocument(documentId: number) {
  return unwrap(api.POST('/api/documents/{document_id}/retry', { params: { path: { document_id: documentId } } }))
}

export const documentSearchQuery = (courseId: number, q: string) =>
  queryOptions({
    queryKey: keys.documentSearch(courseId, q),
    queryFn: ({ signal }) =>
      unwrap(
        api.GET('/api/courses/{course_id}/documents/search', {
          params: { path: { course_id: courseId }, query: { q } },
          signal,
        }),
      ),
    enabled: q.length > 0,
    staleTime: 60_000,
  })

export const documentFileUrl = (documentId: number, page?: number) =>
  `/api/documents/${documentId}/file${page ? `#page=${page}` : ''}`
export const documentPageUrl = (documentId: number, page: number) => `/api/documents/${documentId}/pages/${page}.png`

// ---------- 错题本 ----------

export const mistakesQuery = (filter: MistakeFilter) =>
  queryOptions({
    queryKey: keys.mistakeList(filter),
    queryFn: () => unwrap(api.GET('/api/mistakes', { params: { query: filter } })),
  })

/** 今天到期的题（侧栏的红色数字、到期重做）。 */
export const dueQuery = () =>
  queryOptions({
    queryKey: keys.mistakesDue,
    queryFn: () => unwrap(api.GET('/api/mistakes/due')),
    staleTime: 60_000,
  })

export function fetchDue(filter: Pick<MistakeFilter, 'course' | 'subject'>) {
  return unwrap(api.GET('/api/mistakes/due', { params: { query: filter } }))
}

// ---------- 上传 ----------

export const subjectsQuery = () =>
  queryOptions({
    queryKey: keys.subjects,
    queryFn: () => unwrap(api.GET('/api/subjects')),
    staleTime: Infinity,
  })

export function createCourse(body: Schemas['CourseIn']) {
  return unwrap(api.POST('/api/courses', { body }))
}

export function createLessons(courseId: number, body: Schemas['LessonBatchIn']) {
  return unwrap(api.POST('/api/courses/{course_id}/lessons', { params: { path: { course_id: courseId } }, body }))
}

/** 按文件名、大小、修改时间找回没传完的上传。 */
export function findUnfinished(files: Schemas['FileIn'][]) {
  return unwrap(api.POST('/api/uploads', { body: { files } }))
}

/** 传一片。失败时抛 ApiError（status 为 0 表示网络断了）。 */
export async function putChunk(uploadId: number, index: number, data: ArrayBuffer, sha256: string, signal: AbortSignal) {
  let response: Response
  try {
    response = await fetch(`/api/uploads/${uploadId}/chunks/${index}`, {
      method: 'PUT',
      body: data,
      credentials: 'same-origin',
      signal,
      headers: { 'Content-Type': 'application/octet-stream', 'X-Chunk-SHA256': sha256 },
    })
  } catch (error) {
    if (signal.aborted) throw error
    throw new ApiError(0, 'network', '连不上 WeStudy 服务')
  }
  if (response.ok) return
  const body = await response.json().catch(() => ({}))
  throw new ApiError(response.status, body.code ?? 'error', body.message ?? '出错了，请重试')
}

export function completeUpload(uploadId: number) {
  return unwrap(api.POST('/api/uploads/{upload_id}/complete', { params: { path: { upload_id: uploadId } } }))
}

export function continueLesson(id: number) {
  return unwrap(api.POST('/api/lessons/{lesson_id}/continue', { params: { path: { lesson_id: id } } }))
}

export function continueCourse(id: number) {
  return unwrap(api.POST('/api/courses/{course_id}/continue', { params: { path: { course_id: id } } }))
}

// ---------- 本地模型 ----------

export const localModelsQuery = () =>
  queryOptions({
    queryKey: keys.localModels,
    queryFn: () => unwrap(api.GET('/api/local-models')),
    // 下载和安装时每 1.5 秒看一次进度
    refetchInterval: (query) => (query.state.data?.models.some((m) => m.status === 'downloading') ? 1500 : false),
  })

export function downloadLocalModel(name: string) {
  return unwrap(api.POST('/api/local-models/{name}/download', { params: { path: { name } } }))
}

export function pauseLocalModel(name: string) {
  return unwrap(api.POST('/api/local-models/{name}/pause', { params: { path: { name } } }))
}

export function deleteLocalModel(name: string) {
  return unwrap(api.DELETE('/api/local-models/{name}', { params: { path: { name } } }))
}

export function putDevice(mode: 'auto' | 'cpu') {
  return unwrap(api.PUT('/api/local-models/device', { body: { mode } }))
}

// ---------- 成员协作 ----------

export const membersQuery = (courseId: number) =>
  queryOptions({
    queryKey: keys.members(courseId),
    queryFn: () => unwrap(api.GET('/api/courses/{course_id}/members', { params: { path: { course_id: courseId } } })),
  })

/** 搜已注册的人（按名字或邮箱）。 */
export function searchCandidates(courseId: number, q: string) {
  return unwrap(
    api.GET('/api/courses/{course_id}/members/candidates', { params: { path: { course_id: courseId }, query: { q } } }),
  )
}

export function inviteMember(courseId: number, body: Schemas['InviteMemberIn']) {
  return unwrap(api.POST('/api/courses/{course_id}/members', { params: { path: { course_id: courseId } }, body }))
}

export function changeMemberRole(courseId: number, userId: number, role: 'editor' | 'viewer') {
  return unwrap(
    api.PATCH('/api/courses/{course_id}/members/{user_id}', {
      params: { path: { course_id: courseId, user_id: userId } },
      body: { role },
    }),
  )
}

export function removeMember(courseId: number, userId: number) {
  return unwrap(
    api.DELETE('/api/courses/{course_id}/members/{user_id}', {
      params: { path: { course_id: courseId, user_id: userId } },
    }),
  )
}

/** 我收到的课程邀请（课程库顶部）。 */
export const courseInvitesQuery = () =>
  queryOptions({
    queryKey: keys.courseInvites,
    queryFn: () => unwrap(api.GET('/api/course-invites')),
    staleTime: 60_000,
  })

export function answerCourseInvite(inviteId: number, accept: boolean) {
  const params = { path: { invite_id: inviteId } }
  return unwrap(
    accept
      ? api.POST('/api/course-invites/{invite_id}/accept', { params })
      : api.POST('/api/course-invites/{invite_id}/decline', { params }),
  )
}

// 管理员：平台邀请链接、账号、局域网访问

export const adminInvitesQuery = () =>
  queryOptions({ queryKey: keys.adminInvites, queryFn: () => unwrap(api.GET('/api/admin/invites')) })

export function createInvite() {
  return unwrap(api.POST('/api/admin/invites'))
}

export function revokeInvite(inviteId: number) {
  return unwrap(api.DELETE('/api/admin/invites/{invite_id}', { params: { path: { invite_id: inviteId } } }))
}

export const adminUsersQuery = () =>
  queryOptions({ queryKey: keys.adminUsers, queryFn: () => unwrap(api.GET('/api/admin/users')) })

export function patchUser(userId: number, body: Schemas['UserPatch']) {
  return unwrap(api.PATCH('/api/admin/users/{user_id}', { params: { path: { user_id: userId } }, body }))
}

export const networkQuery = () =>
  queryOptions({ queryKey: keys.network, queryFn: () => unwrap(api.GET('/api/settings/network')) })

export function putNetwork(lan: boolean) {
  return unwrap(api.PUT('/api/settings/network', { body: { lan } }))
}

// ---------- 设置：模型、用量（只有管理员能看） ----------

export const modelSettingsQuery = () =>
  queryOptions({
    queryKey: keys.modelSettings,
    queryFn: () => unwrap(api.GET('/api/settings/model')),
  })

/** 测试并保存：通过了才保存。 */
export function testModel(body: Schemas['ModelTestIn']) {
  return unwrap(api.POST('/api/settings/model/test', { body }))
}

/** 自动重试和高级参数：改了就存。 */
export function putModelSettings(body: Schemas['ModelPatch']) {
  return unwrap(api.PUT('/api/settings/model', { body }))
}

/** 加一个备用模型或改一个已有的（给 id）：和主模型一样，测试通过了才保存。 */
export function testBackupModel(body: Schemas['BackupTestIn']) {
  return unwrap(api.POST('/api/settings/model/backups', { body }))
}

export function deleteBackupModel(id: number) {
  return unwrap(
    api.DELETE('/api/settings/model/backups/{backup_id}', { params: { path: { backup_id: id } } }),
  )
}

/** 备用模型的先后：按新顺序列出全部 id。 */
export function orderBackupModels(ids: number[]) {
  return unwrap(api.PUT('/api/settings/model/backups/order', { body: { ids } }))
}

export const usageQuery = (range: UsageRange) =>
  queryOptions({
    queryKey: keys.usage(range),
    queryFn: () => unwrap(api.GET('/api/usage', { params: { query: { range } } })),
    staleTime: 0,
  })
