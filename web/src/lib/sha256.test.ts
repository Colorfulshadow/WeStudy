import { describe, expect, it } from 'vitest'

import { sha256Fallback, sha256Hex } from './sha256'

function randomBytes(length: number): Uint8Array<ArrayBuffer> {
  const bytes = new Uint8Array(length)
  // getRandomValues 一次最多 65536 字节
  for (let offset = 0; offset < length; offset += 65_536) {
    crypto.getRandomValues(bytes.subarray(offset, Math.min(length, offset + 65_536)))
  }
  return bytes
}

describe('分片校验值', () => {
  it('纯 TypeScript 的实现和标准结果一致', async () => {
    const text = (value: string) => new TextEncoder().encode(value)
    expect(sha256Fallback(text(''))).toBe('e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855')
    expect(sha256Fallback(text('abc'))).toBe('ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad')
    // 各种长度（跨过 55、56、64 字节这些补位边界）都和 WebCrypto 的结果对得上
    for (const length of [1, 55, 56, 63, 64, 65, 119, 120, 1000, 70_001]) {
      const data = randomBytes(length)
      expect(sha256Fallback(data)).toBe(await sha256Hex(data.buffer))
    }
  })
})
