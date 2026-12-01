import { describe, expect, it } from 'vitest'

import { PlayTracker } from './playTracker'

/** 从 from 播到 to，每 250ms（媒体时间乘倍速）报一次位置 */
function play(tracker: PlayTracker, from: number, to: number, rate = 1) {
  for (let ms = from; ms <= to; ms += 250 * rate) tracker.update(ms, rate)
}

describe('实际播放过哪几段', () => {
  it('连着播是一段；暂停就结束这一段', () => {
    const tracker = new PlayTracker()
    play(tracker, 10_000, 20_000)
    tracker.stop()
    expect(tracker.take()).toEqual([[10_000, 20_000]])
    expect(tracker.take()).toEqual([])
  })

  it('跳过去的那一截不算：拖进度条以后是新的一段', () => {
    const tracker = new PlayTracker()
    play(tracker, 0, 5_000)
    play(tracker, 60_000, 63_000) // 一下子往前跳了 55 秒
    tracker.stop()
    expect(tracker.take()).toEqual([
      [0, 5_000],
      [60_000, 63_000],
    ])
  })

  it('往回拖也断开', () => {
    const tracker = new PlayTracker()
    play(tracker, 30_000, 40_000)
    play(tracker, 10_000, 12_000)
    tracker.stop()
    expect(tracker.take()).toEqual([
      [30_000, 40_000],
      [10_000, 12_000],
    ])
  })

  it('4 倍速看也算连着看', () => {
    const tracker = new PlayTracker()
    play(tracker, 0, 120_000, 4)
    tracker.stop()
    expect(tracker.take()).toEqual([[0, 120_000]])
  })

  it('正在播的时候报一次：报到现在，接着从现在算，不重复', () => {
    const tracker = new PlayTracker()
    play(tracker, 0, 10_000)
    expect(tracker.pending).toBe(true)
    expect(tracker.take()).toEqual([[0, 10_000]])
    play(tracker, 10_250, 15_000)
    tracker.stop()
    expect(tracker.take()).toEqual([[10_000, 15_000]])
  })

  it('刚播就停的零碎不报', () => {
    const tracker = new PlayTracker()
    play(tracker, 0, 250)
    tracker.stop()
    expect(tracker.pending).toBe(false)
    expect(tracker.take()).toEqual([])
  })
})
