// 上传时的自动标题和自动排序（DESIGN.md 2.1）。不调用模型，纯规则。

export interface AutoTitle {
  title: string
  /** 文件名里认出的序号；没有就是 null */
  seq: number | null
  /** 文件名只剩数字或日期（例如 VID_20250312_1430）：先用它，整理时让模型给一个标题 */
  weak: boolean
}

const CN_DIGITS: Record<string, number> = {
  零: 0, 一: 1, 二: 2, 两: 2, 三: 3, 四: 4, 五: 5, 六: 6, 七: 7, 八: 8, 九: 9,
}

/** “十二”“二十”“一百零三”→ 数字；认不出返回 null */
export function chineseNumber(text: string): number | null {
  if (/^\d+$/.test(text)) return Number(text)
  let total = 0
  let current = 0
  for (const char of text) {
    if (char in CN_DIGITS) current = CN_DIGITS[char]!
    else if (char === '十') {
      total += (current || 1) * 10
      current = 0
    } else if (char === '百') {
      total += (current || 1) * 100
      current = 0
    } else return null
  }
  return total + current
}

const EXTENSION = /\.[A-Za-z0-9]{2,5}$/
const BRACKETS = /[[【][^\]】]*[\]】]/g
const RESOLUTION = /(?<![A-Za-z0-9])(?:\d{3,4}[pP]|[248][kK]|\d{3,4}[xX×]\d{3,4}|[hH]\.?26[45]|HEVC|AVC|AAC)(?![A-Za-z0-9])/g
const DATE = /(?<!\d)(?:19|20)\d{2}[-._年]?(?:0?[1-9]|1[0-2])[-._月]?(?:0?[1-9]|[12]\d|3[01])日?(?!\d)/g
const CAMERA_PREFIX = /^(?:VID|IMG|MOV|MVI|DSC|REC|PXL|video|record(?:ing)?|screen[ _-]?record(?:ing)?|录屏|屏幕录制|录制)/i
const NUMERAL = '\\d{1,3}|[零一二两三四五六七八九十百]{1,5}'
/** “第12讲”“第 12 课”“第十二节” */
const ORDINAL = new RegExp(`第\\s*(${NUMERAL})\\s*[讲課课节節集章回期次]`)
/** 开头的 “12-”“12.”“L12”“Lecture 12”“P12”“EP12” */
const LEADING = /^(?:lecture|lesson|lec|ep|[lp])?\s*0*(\d{1,3})(?=$|[\s\-–—_.、:：)）])/i
/** 结尾的 “-12”“_12”“ 12” */
const TRAILING = /[\s\-–—_]0*(\d{1,3})$/

function tidy(text: string): string {
  return text
    .replace(/[_\s]+/g, ' ')
    .replace(/^[\s\-–—_.、:：·|()（）]+|[\s\-–—_.、:：·|(（]+$/g, '')
    .trim()
}

function stemOf(filename: string): string {
  return filename.replace(EXTENSION, '')
}

function numbered(seq: number | null, before: string, after: string): AutoTitle {
  // 序号后面有内容就用后面的（前面多半是课程名）；没有就用前面的
  const topic = after || before
  if (seq === null) return { title: topic, seq: null, weak: false }
  return { title: topic ? `第${seq}讲：${topic}` : `第${seq}讲`, seq, weak: false }
}

/** 01 函数与极限 1080P.mp4 → 第1讲：函数与极限 */
export function autoTitle(filename: string): AutoTitle {
  const stem = stemOf(filename)

  // 去掉相机 / 录屏前缀和分隔符以后只剩数字：这个名字说明不了内容
  const bare = stem.replace(CAMERA_PREFIX, '').replace(/[\s\-_.:：()（）]+/g, '')
  if (/^\d*$/.test(bare)) {
    const short = /^0*(\d{1,3})$/.exec(stem.trim())
    if (short) return { title: `第${Number(short[1])}讲`, seq: Number(short[1]), weak: true }
    return { title: stem, seq: null, weak: true }
  }

  const rest = tidy(stem.replace(BRACKETS, ' ').replace(RESOLUTION, ' ').replace(DATE, ' '))
  const ordinal = ORDINAL.exec(rest)
  if (ordinal) {
    const before = tidy(rest.slice(0, ordinal.index))
    return numbered(chineseNumber(ordinal[1]!), before, tidy(rest.slice(ordinal.index + ordinal[0].length)))
  }
  const leading = LEADING.exec(rest)
  if (leading) return numbered(Number(leading[1]), '', tidy(rest.slice(leading[0].length)))
  const trailing = TRAILING.exec(rest)
  if (trailing) return numbered(Number(trailing[1]), tidy(rest.slice(0, trailing.index)), '')
  return { title: rest || stem, seq: null, weak: false }
}

/** 两个名字开头相同的部分（多半是课程名），停在数字前面。 */
function pairPrefix(a: string, b: string): string {
  let length = 0
  while (length < a.length && length < b.length && a[length] === b[length]) length += 1
  return a.slice(0, length).replace(/(?:第\s*)?[\d零一二两三四五六七八九十百]*$/, '')
}

/** 一批文件名里大多数（至少一半）开头相同的部分。混进一两个名字不一样的（“答疑.mp4”）不影响。 */
function sharedPrefix(stems: string[]): string {
  if (stems.length < 2) return ''
  const candidates = new Set<string>()
  for (let i = 0; i < stems.length; i++) {
    for (let j = i + 1; j < stems.length; j++) {
      const prefix = pairPrefix(stems[i]!, stems[j]!)
      if (prefix.trim()) candidates.add(prefix)
    }
  }
  let best = ''
  let bestCount = 0
  for (const prefix of candidates) {
    const count = stems.filter((stem) => stem.startsWith(prefix)).length
    // 用它开头的文件最多的那个；一样多时取更长的
    if (count > bestCount || (count === bestCount && prefix.length > best.length)) {
      best = prefix
      bestCount = count
    }
  }
  return bestCount >= 2 && bestCount * 2 >= stems.length ? best : ''
}

/** 文件名开头是课程名（中间的空格、间隔号可有可无）时，课程名占了多少个字符；不是就返回 0。 */
function courseNameLength(stem: string, courseName: string): number {
  const chars = [...courseName.replace(/[\s·・\-_]+/g, '')]
  if (chars.length < 2) return 0
  const pattern = chars.map((char) => char.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('[\\s·・\\-_]*')
  return new RegExp(`^${pattern}`, 'i').exec(stem)?.[0].length ?? 0
}

/** 一批文件一起起名：单看认不出序号时，去掉开头的课程名（大家开头相同的部分，或者已知的课程名）再认一次。
 *  “高数基础 01 函数”“高数基础 02 极限” → 第1讲：函数、第2讲：极限 */
export function autoTitles(filenames: string[], courseName = ''): AutoTitle[] {
  const prefix = sharedPrefix(filenames.map(stemOf))
  return filenames.map((filename) => {
    const own = autoTitle(filename)
    if (own.seq !== null || own.weak) return own
    const skip =
      prefix && filename.startsWith(prefix) ? prefix.length : courseNameLength(stemOf(filename), courseName)
    if (!skip) return own
    const without = autoTitle(filename.slice(skip))
    return without.seq !== null && !without.weak ? without : own
  })
}

export interface Sortable {
  seq: number | null
  /** 文件的修改时间（毫秒） */
  modified: number
  name: string
}

/** 有序号的按序号（数字按大小比）排在前面；没有序号的按文件修改时间排在后面。 */
export function compareForUpload(a: Sortable, b: Sortable): number {
  if (a.seq !== null && b.seq !== null) return a.seq - b.seq || a.name.localeCompare(b.name, 'zh-CN', { numeric: true })
  if (a.seq !== null) return -1
  if (b.seq !== null) return 1
  return a.modified - b.modified || a.name.localeCompare(b.name, 'zh-CN', { numeric: true })
}

/** 给新课程起名：这批文件名的公共前缀；只有一个文件时取序号前面的部分。 */
export function commonName(filenames: string[]): string {
  const stems = filenames.map((name) => stemOf(name).replace(BRACKETS, ' ').trim())
  if (stems.length === 1) {
    const rest = tidy(stems[0]!.replace(RESOLUTION, ' ').replace(DATE, ' '))
    const ordinal = ORDINAL.exec(rest)
    if (ordinal) return tidy(rest.slice(0, ordinal.index))
    const single = autoTitle(filenames[0]!)
    return single.weak || single.seq !== null ? '' : single.title
  }
  return tidy(sharedPrefix(stems))
}

/** 按课程名里的关键词猜科目；猜不出返回空字符串，让用户自己选。 */
export function guessSubject(courseName: string, subjects: { name: string; keywords: string[] }[]): string {
  const name = courseName.toLowerCase()
  if (!name) return ''
  let best = ''
  let bestLength = 0
  for (const subject of subjects) {
    for (const keyword of subject.keywords) {
      // 命中的关键词越长越可信（“计算机网络”比“网络”具体）
      if (keyword.length > bestLength && name.includes(keyword.toLowerCase())) {
        best = subject.name
        bestLength = keyword.length
      }
    }
  }
  return best
}
