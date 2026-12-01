// 一个上传分片的 SHA-256（小写十六进制）。
// 浏览器自带的 WebCrypto 只在安全环境（HTTPS、localhost）里有；别人用 http://电脑的IP 访问时没有，
// 所以带一份纯 TypeScript 的实现兜底。

const K = new Uint32Array(64)
{
  // 前 64 个素数的立方根的小数部分
  let found = 0
  for (let candidate = 2; found < 64; candidate += 1) {
    let prime = true
    for (let divisor = 2; divisor * divisor <= candidate; divisor += 1) {
      if (candidate % divisor === 0) {
        prime = false
        break
      }
    }
    if (prime) {
      const root = Math.cbrt(candidate)
      K[found++] = Math.floor((root - Math.floor(root)) * 2 ** 32)
    }
  }
}

function hex(words: Uint32Array | Uint8Array, width: number): string {
  return Array.from(words, (word) => word.toString(16).padStart(width, '0')).join('')
}

export function sha256Fallback(data: Uint8Array): string {
  const state = new Uint32Array([
    0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19,
  ])
  // 补位：一个 1，若干个 0，最后 64 位写原文的比特数
  const padded = new Uint8Array(Math.ceil((data.length + 9) / 64) * 64)
  padded.set(data)
  padded[data.length] = 0x80
  const view = new DataView(padded.buffer)
  view.setUint32(padded.length - 8, Math.floor((data.length * 8) / 2 ** 32))
  view.setUint32(padded.length - 4, (data.length * 8) >>> 0)

  const w = new Uint32Array(64)
  for (let offset = 0; offset < padded.length; offset += 64) {
    for (let i = 0; i < 16; i++) w[i] = view.getUint32(offset + i * 4)
    for (let i = 16; i < 64; i++) {
      const x = w[i - 15]!
      const y = w[i - 2]!
      const s0 = ((x >>> 7) | (x << 25)) ^ ((x >>> 18) | (x << 14)) ^ (x >>> 3)
      const s1 = ((y >>> 17) | (y << 15)) ^ ((y >>> 19) | (y << 13)) ^ (y >>> 10)
      w[i] = (w[i - 16]! + s0 + w[i - 7]! + s1) >>> 0
    }
    let [a, b, c, d, e, f, g, h] = state as unknown as number[]
    for (let i = 0; i < 64; i++) {
      const S1 = ((e! >>> 6) | (e! << 26)) ^ ((e! >>> 11) | (e! << 21)) ^ ((e! >>> 25) | (e! << 7))
      const ch = (e! & f!) ^ (~e! & g!)
      const t1 = (h! + S1 + ch + K[i]! + w[i]!) >>> 0
      const S0 = ((a! >>> 2) | (a! << 30)) ^ ((a! >>> 13) | (a! << 19)) ^ ((a! >>> 22) | (a! << 10))
      const maj = (a! & b!) ^ (a! & c!) ^ (b! & c!)
      const t2 = (S0 + maj) >>> 0
      h = g
      g = f
      f = e
      e = (d! + t1) >>> 0
      d = c
      c = b
      b = a
      a = (t1 + t2) >>> 0
    }
    state[0] = (state[0]! + a!) >>> 0
    state[1] = (state[1]! + b!) >>> 0
    state[2] = (state[2]! + c!) >>> 0
    state[3] = (state[3]! + d!) >>> 0
    state[4] = (state[4]! + e!) >>> 0
    state[5] = (state[5]! + f!) >>> 0
    state[6] = (state[6]! + g!) >>> 0
    state[7] = (state[7]! + h!) >>> 0
  }
  return hex(state, 8)
}

export async function sha256Hex(data: ArrayBuffer): Promise<string> {
  if (globalThis.crypto?.subtle) {
    return hex(new Uint8Array(await crypto.subtle.digest('SHA-256', data)), 2)
  }
  return sha256Fallback(new Uint8Array(data))
}
