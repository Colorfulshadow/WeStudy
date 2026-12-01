// 单元还没有练习题时（从旧系统搬来的单元就是这样），翻到“做一题”才让模型出一道。
// 出题的请求发出去以后，题的编号写回单元，之后由 PracticeCard 接手（出题中 → 出好了）。
import { shallowRef, watch } from 'vue'

import { ApiError, errorMessage } from '@/api/client'
import { createUnitPractice, keys, queryClient, type UnitDetail } from '@/api/queries'

export interface PracticeFailure {
  /** no_model：还没有配置模型 */
  code: string
  message: string
}

export function useUnitPractice(unit: () => UnitDetail, onPracticePage: () => boolean) {
  /** 正在为哪个单元发请求 */
  const requestingFor = shallowRef<number | null>(null)
  /** 已经自动要过题的单元：不重复要，失败以后由用户点“再试一次” */
  let askedFor: number | null = null
  const failure = shallowRef<PracticeFailure | null>(null)

  async function request() {
    const unitId = unit().id
    if (requestingFor.value !== null) return
    requestingFor.value = unitId
    askedFor = unitId
    failure.value = null
    try {
      const item = await createUnitPractice(unitId)
      queryClient.setQueryData<UnitDetail>(keys.unit(unitId), (old) => old && { ...old, practice_id: item.id })
      // 上次没出成、这次重新出：让 PracticeCard 重新取这道题
      await queryClient.invalidateQueries({ queryKey: keys.practice(item.id) })
    } catch (error) {
      if (unit().id === unitId) {
        failure.value = { code: error instanceof ApiError ? error.code : 'error', message: errorMessage(error) }
      }
    } finally {
      requestingFor.value = null
      requestIfNeeded() // 等的时候换了单元：给现在这个单元出
    }
  }

  function requestIfNeeded() {
    const current = unit()
    if (onPracticePage() && !current.practice_id && askedFor !== current.id) void request()
  }

  watch(
    [() => unit().id, onPracticePage, () => unit().practice_id],
    (now, before) => {
      if (before && now[0] !== before[0]) failure.value = null
      requestIfNeeded()
    },
    { immediate: true },
  )

  return { failure, request }
}
