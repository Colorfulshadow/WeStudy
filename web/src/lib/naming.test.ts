import { describe, expect, it } from 'vitest'

import { autoTitle, autoTitles, chineseNumber, commonName, compareForUpload, guessSubject } from './naming'

describe('自动标题', () => {
  it.each([
    ['01 函数与极限 1080P.mp4', '第1讲：函数与极限', 1],
    ['02 数列极限.mp4', '第2讲：数列极限', 2],
    ['第12讲 定积分的换元法.mp4', '第12讲：定积分的换元法', 12],
    ['第 12 讲：定积分的换元法.mkv', '第12讲：定积分的换元法', 12],
    ['12-分部积分法.mp4', '第12讲：分部积分法', 12],
    ['L12 Integration by parts.mp4', '第12讲：Integration by parts', 12],
    ['Lecture 12 - Integration.mp4', '第12讲：Integration', 12],
    ['高数基础 第十二讲 定积分.mp4', '第12讲：定积分', 12],
    ['[B站搬运] 03.函数极限计算 4K.mp4', '第3讲：函数极限计算', 3],
    ['线性代数强化-07.mp4', '第7讲：线性代数强化', 7],
    ['P5 矩阵的秩【完整版】.mp4', '第5讲：矩阵的秩', 5],
    ['2025-03-12 概率论 第3课.mp4', '第3讲：概率论', 3],
  ])('%s → %s', (filename, title, seq) => {
    expect(autoTitle(filename)).toEqual({ title, seq, weak: false })
  })

  it('没有序号的保留原名', () => {
    expect(autoTitle('期末串讲.mp4')).toEqual({ title: '期末串讲', seq: null, weak: false })
    expect(autoTitle('考研数学 1080p.mp4')).toEqual({ title: '考研数学', seq: null, weak: false })
    expect(autoTitle('线性代数 3 小时速成.mp4').seq).toBeNull() // 中间的数字不当序号
  })

  it.each(['VID_20250312_1430.mp4', 'IMG_1234.MOV', '20250312.mp4', '录屏 2025-03-12 14.30.05.mp4'])(
    '%s 只有数字或日期：先用文件名，等模型给标题',
    (filename) => {
      const result = autoTitle(filename)
      expect(result.weak).toBe(true)
      expect(result.seq).toBeNull()
      expect(result.title).toBe(filename.replace(/\.\w+$/, ''))
    },
  )

  it('文件名只是一个序号：排序用它，标题等模型给', () => {
    expect(autoTitle('08.mp4')).toEqual({ title: '第8讲', seq: 8, weak: true })
  })

  it('一批文件开头相同（课程名）：去掉以后再认序号', () => {
    const titles = autoTitles(['高数基础 01 函数.mp4', '高数基础 02 极限.mp4', '高数基础 10 定积分.mp4'])
    expect(titles.map((t) => t.title)).toEqual(['第1讲：函数', '第2讲：极限', '第10讲：定积分'])
    expect(titles.map((t) => t.seq)).toEqual([1, 2, 10])
    // 本来就认得出的不受影响
    expect(autoTitles(['第1讲 函数.mp4', '第2讲 极限.mp4']).map((t) => t.title)).toEqual(['第1讲：函数', '第2讲：极限'])
    expect(autoTitles(['期末串讲.mp4', '期末答疑.mp4']).map((t) => t.seq)).toEqual([null, null])
  })

  it('混进一两个名字不一样的文件：其余的照样去掉课程名', () => {
    const titles = autoTitles(['线代强化 01 行列式.mp4', '答疑.mp4', '线代强化 02 矩阵.mp4', '线代强化 03 向量.mp4'])
    expect(titles.map((t) => t.title)).toEqual(['第1讲：行列式', '答疑', '第2讲：矩阵', '第3讲：向量'])
    expect(commonName(['线代强化 01 行列式.mp4', '答疑.mp4', '线代强化 02 矩阵.mp4'])).toBe('线代强化')
    // 各不相同的名字没有“大多数”
    expect(commonName(['导数.mp4', '积分.mp4', '级数.mp4'])).toBe('')
  })

  it('往已有课程里加一个文件：文件名开头是课程名，去掉以后再认序号', () => {
    expect(autoTitles(['线代强化 03 行列式的展开.mp4'], '线代强化')[0]).toEqual({
      title: '第3讲：行列式的展开',
      seq: 3,
      weak: false,
    })
    // 课程名里的间隔号、空格可有可无
    expect(autoTitles(['高等数学基础-07-导数.mp4'], '高等数学·基础')[0]!.title).toBe('第7讲：导数')
    expect(autoTitles(['期末答疑.mp4'], '线代强化')[0]!.seq).toBeNull()
  })

  it('中文数字', () => {
    expect(chineseNumber('十二')).toBe(12)
    expect(chineseNumber('二十')).toBe(20)
    expect(chineseNumber('一百零三')).toBe(103)
    expect(chineseNumber('7')).toBe(7)
    expect(chineseNumber('甲')).toBeNull()
  })
})

describe('自动排序', () => {
  it('数字按大小比：第 2 讲在第 10 讲前面；没有序号的按修改时间排在最后', () => {
    const files = [
      { name: '10 定积分.mp4', modified: 5 },
      { name: '答疑.mp4', modified: 9 },
      { name: '2 极限.mp4', modified: 7 },
      { name: '开班说明.mp4', modified: 1 },
      { name: '1 函数.mp4', modified: 8 },
    ].map((file) => ({ ...file, seq: autoTitle(file.name).seq }))
    expect(files.sort(compareForUpload).map((file) => file.name)).toEqual([
      '1 函数.mp4',
      '2 极限.mp4',
      '10 定积分.mp4',
      '开班说明.mp4',
      '答疑.mp4',
    ])
  })
})

describe('新课程的名称和科目', () => {
  it('取这批文件名的公共前缀', () => {
    expect(commonName(['高数基础 第1讲 函数.mp4', '高数基础 第2讲 极限.mp4', '高数基础 第10讲 积分.mp4'])).toBe('高数基础')
    expect(commonName(['线性代数强化-01.mp4', '线性代数强化-02.mp4'])).toBe('线性代数强化')
    expect(commonName(['01 函数.mp4', '02 极限.mp4'])).toBe('')
  })

  it('只有一个文件：取序号前面的部分，没有序号就用文件名', () => {
    expect(commonName(['高数基础 第3讲 导数.mp4'])).toBe('高数基础')
    expect(commonName(['期末串讲.mp4'])).toBe('期末串讲')
    expect(commonName(['03 导数.mp4'])).toBe('')
  })

  it('按关键词猜科目，猜不出留空', () => {
    const subjects = [
      { name: '数学', keywords: ['高数', '线代', '概率'] },
      { name: '计算机', keywords: ['数据结构', '408', '计算机网络'] },
      { name: '英语', keywords: ['英语', '阅读'] },
    ]
    expect(guessSubject('高数基础', subjects)).toBe('数学')
    expect(guessSubject('408 数据结构', subjects)).toBe('计算机')
    expect(guessSubject('考研英语阅读', subjects)).toBe('英语')
    expect(guessSubject('书法入门', subjects)).toBe('')
  })
})
