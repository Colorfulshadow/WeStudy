import { describe, expect, it } from 'vitest'

import { compile } from './expr'

describe('表达式', () => {
  const at = (source: string, x: number) => compile(source)({ x })

  it('省略乘号、乘方、函数', () => {
    expect(at('2x^2 - 3x + 1', 2)).toBe(3)
    expect(at('x(x-1)', 3)).toBe(6)
    expect(at('2sin(x)cos(x)', Math.PI / 4)).toBeCloseTo(1)
    expect(at('sin x^2', 2)).toBeCloseTo(Math.sin(4))
    expect(at('-x^2', 3)).toBe(-9)
    expect(at('e^(-x^2/2)', 0)).toBe(1)
    expect(at('2pi', 0)).toBeCloseTo(2 * Math.PI)
    expect(at('ln(e^x)', 1.5)).toBeCloseTo(1.5)
  })

  it('负数开奇次方取实数值', () => {
    expect(at('x^(1/3)', -8)).toBeCloseTo(-2)
    expect(at('x^(2/3)', -8)).toBeCloseTo(4)
    expect(at('sqrt(x)', -1)).toBeNaN()
  })

  it('LaTeX 和 Unicode 的写法也认', () => {
    expect(at('\\sin(\\pi x)', 0.5)).toBeCloseTo(1)
    expect(at('x·2 − 1', 3)).toBe(5)
    expect(at('e^{2x}', 0)).toBe(1)
  })

  it('不认识的名字报错，不会执行任意代码', () => {
    expect(() => compile('alert(1)')).toThrow()
    expect(() => compile('constructor')).toThrow()
    expect(() => compile('x +')).toThrow()
  })
})
