// 图里的表达式：2x^2 - sin(x)、e^(-x^2/2)、x^(1/3)。只认四则运算、乘方和白名单里的函数、常数，
// 编译成闭包，不经过 eval，模型写的东西不会被当成代码执行。

export type Env = Readonly<Record<string, number>>
export type Fn = (env: Env) => number

export const CONSTANTS: Record<string, number> = { pi: Math.PI, e: Math.E }
export const FUNCTIONS: Record<string, (...args: number[]) => number> = {
  sin: Math.sin,
  cos: Math.cos,
  tan: Math.tan,
  cot: (v) => 1 / Math.tan(v),
  sec: (v) => 1 / Math.cos(v),
  csc: (v) => 1 / Math.sin(v),
  arcsin: Math.asin,
  arccos: Math.acos,
  arctan: Math.atan,
  asin: Math.asin,
  acos: Math.acos,
  atan: Math.atan,
  sinh: Math.sinh,
  cosh: Math.cosh,
  tanh: Math.tanh,
  exp: Math.exp,
  ln: Math.log,
  lg: Math.log10,
  // log(x) 是自然对数，log(a, x) 以 a 为底
  log: (...v) => (v.length > 1 ? Math.log(v[1]!) / Math.log(v[0]!) : Math.log(v[0]!)),
  sqrt: Math.sqrt,
  cbrt: Math.cbrt,
  abs: Math.abs,
  sign: Math.sign,
  sgn: Math.sign,
  floor: Math.floor,
  ceil: Math.ceil,
  min: Math.min,
  max: Math.max,
}

/** 负数开奇次方照数学习惯取实数值：x^(1/3)、x^(2/3) 在 x<0 时也有图像。 */
export function power(base: number, exponent: number): number {
  if (base >= 0 || Number.isInteger(exponent)) return base ** exponent
  for (let q = 3; q <= 15; q += 2) {
    const p = exponent * q
    if (Math.abs(p - Math.round(p)) < 1e-9) return (Math.round(p) % 2 === 0 ? 1 : -1) * (-base) ** exponent
  }
  return NaN
}

export type Token = { kind: 'num'; value: number } | { kind: 'name'; value: string } | { kind: 'op'; value: string }

export function normalize(source: string): string {
  return source
    .toLowerCase()
    .replace(/\\(left|right)\b/g, '')
    .replace(/\\(cdot|times)\b/g, '*')
    .replace(/\\/g, '')
    .replaceAll('**', '^')
    .replace(/[×·⋅∗]/g, '*')
    .replace(/[−–]/g, '-')
    .replaceAll('÷', '/')
    .replaceAll('π', 'pi')
    .replaceAll('√', 'sqrt')
    .replace(/[{[]/g, '(')
    .replace(/[}\]]/g, ')')
}

export function tokenize(source: string, vars: readonly string[]): Token[] {
  const text = normalize(source)
  // 字母连写时按已知的名字从长到短切开：sinx → sin x，2pix → 2 pi x
  const names = [...Object.keys(FUNCTIONS), ...Object.keys(CONSTANTS), ...vars].sort((a, b) => b.length - a.length)
  const tokens: Token[] = []
  let at = 0
  while (at < text.length) {
    const rest = text.slice(at)
    const space = /^\s+/.exec(rest)
    const number = /^(\d+\.?\d*|\.\d+)/.exec(rest)
    const word = /^[a-z]+/.exec(rest)
    if (space) {
      at += space[0].length
    } else if (number) {
      tokens.push({ kind: 'num', value: Number(number[0]) })
      at += number[0].length
    } else if (word) {
      let run = word[0]
      at += run.length
      while (run) {
        const name = names.find((candidate) => run.startsWith(candidate))
        if (!name) throw new Error(`不认识 ${run}`)
        tokens.push({ kind: 'name', value: name })
        run = run.slice(name.length)
      }
    } else if ('+-*/^(),'.includes(rest[0]!)) {
      tokens.push({ kind: 'op', value: rest[0]! })
      at += 1
    } else {
      throw new Error(`不认识 ${rest[0]}`)
    }
  }
  return tokens
}

/** 编译成函数。支持 + - * / ^、省略乘号（2x、x(x-1)、2sin(x)）、sin x 这种不带括号的写法。 */
export function compile(source: string, vars: readonly string[] = ['x']): Fn {
  const tokens = tokenize(source, vars)
  let pos = 0
  const isOp = (value: string) => {
    const token = tokens[pos]
    return token?.kind === 'op' && token.value === value
  }
  const expect = (value: string) => {
    if (!isOp(value)) throw new Error(`缺少 ${value}`)
    pos += 1
  }

  function sum(): Fn {
    let left = product()
    while (isOp('+') || isOp('-')) {
      const minus = isOp('-')
      pos += 1
      const right = product()
      const before = left
      left = minus ? (env) => before(env) - right(env) : (env) => before(env) + right(env)
    }
    return left
  }

  function product(): Fn {
    let left = unary()
    for (;;) {
      const token = tokens[pos]
      if (isOp('*') || isOp('/')) {
        const divide = isOp('/')
        pos += 1
        const right = unary()
        const before = left
        left = divide ? (env) => before(env) / right(env) : (env) => before(env) * right(env)
      } else if (token && (token.kind !== 'op' || token.value === '(')) {
        const right = raised()
        const before = left
        left = (env) => before(env) * right(env)
      } else {
        return left
      }
    }
  }

  function unary(): Fn {
    if (isOp('-')) {
      pos += 1
      const inner = unary()
      return (env) => -inner(env)
    }
    if (isOp('+')) {
      pos += 1
      return unary()
    }
    return raised()
  }

  function raised(): Fn {
    const base = primary()
    if (!isOp('^')) return base
    pos += 1
    const exponent = unary()
    return (env) => power(base(env), exponent(env))
  }

  function primary(): Fn {
    const token = tokens[pos]
    pos += 1
    if (!token) throw new Error('表达式不完整')
    if (token.kind === 'num') return () => token.value
    if (token.kind === 'op') {
      if (token.value !== '(') throw new Error(`多了 ${token.value}`)
      const inner = sum()
      expect(')')
      return inner
    }
    const name = token.value
    if (Object.hasOwn(CONSTANTS, name)) {
      const value = CONSTANTS[name]!
      return () => value
    }
    if (vars.includes(name)) return (env) => env[name] ?? NaN
    const fn = FUNCTIONS[name]!
    if (isOp('(')) {
      pos += 1
      const args = [sum()]
      while (isOp(',')) {
        pos += 1
        args.push(sum())
      }
      expect(')')
      if (args.length === 1) {
        const only = args[0]!
        return (env) => fn(only(env))
      }
      return (env) => fn(...args.map((arg) => arg(env)))
    }
    // sin x：不带括号时作用在紧跟的一个因子上（含乘方）
    const arg = raised()
    return (env) => fn(arg(env))
  }

  const result = sum()
  if (pos < tokens.length) throw new Error('表达式有多余的部分')
  return result
}

export function evaluate(source: string): number {
  const value = compile(source, [])({})
  if (!Number.isFinite(value)) throw new Error(`${source} 不是数`)
  return value
}
