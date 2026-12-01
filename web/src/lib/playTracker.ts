// 视频实际播放过哪几段（看视频也算学习，DESIGN.md 2.2“算已学的规则”）。纯逻辑，播放器每次 timeupdate 告诉它位置。
// 播放着、相邻两次位置之间往前走了一小段，就算连着看过；拖进度条、跳过闲话、点时间戳跳过去的那一截不算。倍速看也算。

/** 短于这么长的一段不报（刚播就暂停、跳来跳去） */
const MIN_RANGE_MS = 500
/** timeupdate 大约每 0.25 秒一次（后台时更慢）：1 倍速时两次之间最多往前走这么多，倍速时按倍数放宽 */
const MAX_STEP_MS = 2500

export class PlayTracker {
  /** 正在连着播的这一段 [开始, 现在]；没在播或刚跳过时是 null */
  private run: [number, number] | null = null
  /** 播完了、还没报的几段 */
  private played: [number, number][] = []

  /** 播放中位置到了 ms（rate：现在的倍速） */
  update(ms: number, rate = 1) {
    const run = this.run
    if (run && ms >= run[1] && ms - run[1] <= MAX_STEP_MS * Math.max(1, rate)) run[1] = ms
    else {
      this.stop()
      this.run = [ms, ms]
    }
  }

  /** 暂停、跳走：这一段到此为止 */
  stop() {
    if (this.run && this.run[1] - this.run[0] >= MIN_RANGE_MS) this.played.push(rounded(this.run))
    this.run = null
  }

  /** 有没有还没报的 */
  get pending(): boolean {
    return this.played.length > 0 || (!!this.run && this.run[1] - this.run[0] >= MIN_RANGE_MS)
  }

  /** 取走还没报的几段；正在播的这一段报到现在，接着从现在算 */
  take(): [number, number][] {
    const run = this.run
    if (run && run[1] - run[0] >= MIN_RANGE_MS) {
      this.played.push(rounded(run))
      this.run = [run[1], run[1]]
    }
    const out = this.played
    this.played = []
    return out
  }
}

const rounded = ([start, end]: [number, number]): [number, number] => [Math.round(start), Math.round(end)]
