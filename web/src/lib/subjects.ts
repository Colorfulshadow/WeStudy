// 科目：分组、排序、封面底色。科目列表从已有课程自动生成，不用维护。
import type { CourseCard } from '@/api/queries'

/** 没填科目的课程归在这一组 */
export const NO_SUBJECT = '未分类'

const KNOWN_TINTS: Record<string, string> = {
  数学: 'var(--tint-1)',
  英语: 'var(--tint-2)',
  政治: 'var(--tint-3)',
  计算机: 'var(--tint-4)',
}
const OTHER_TINTS = ['var(--tint-5)', 'var(--tint-6)', 'var(--tint-3)', 'var(--tint-4)']

/** 科目只用极浅的底色区分；同一个科目永远是同一个颜色。 */
export function subjectTint(subject: string): string {
  const known = KNOWN_TINTS[subject]
  if (known) return known
  let hash = 0
  for (const char of subject) hash = (hash * 31 + char.codePointAt(0)!) % 997
  return OTHER_TINTS[hash % OTHER_TINTS.length]!
}

export interface SubjectGroup {
  subject: string
  courses: CourseCard[]
}

/** 按科目分组：课程多的科目排前面，没填科目的排最后；组内按分类、名称排。 */
export function groupBySubject(courses: CourseCard[]): SubjectGroup[] {
  const groups = new Map<string, CourseCard[]>()
  for (const course of courses) {
    const subject = course.subject || NO_SUBJECT
    const list = groups.get(subject) ?? []
    list.push(course)
    groups.set(subject, list)
  }
  return [...groups.entries()]
    .map(([subject, list]) => ({
      subject,
      courses: [...list].sort(
        (a, b) => a.category.localeCompare(b.category, 'zh-CN') || a.name.localeCompare(b.name, 'zh-CN'),
      ),
    }))
    .sort(
      (a, b) =>
        Number(a.subject === NO_SUBJECT) - Number(b.subject === NO_SUBJECT) ||
        b.courses.length - a.courses.length ||
        a.subject.localeCompare(b.subject, 'zh-CN'),
    )
}
