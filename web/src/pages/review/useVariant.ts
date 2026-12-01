// “换一道同类题”：错题面板和到期重做都用。当前正在做的是原题，还是换出来的那道。
import { computed, type MaybeRefOrGetter, shallowRef, toValue, watch } from 'vue'

import { errorMessage } from '@/api/client'
import { createVariant } from '@/api/queries'
import { toast } from '@/ui/toaster'

export function useVariant(originalId: MaybeRefOrGetter<number | null>) {
  const variantId = shallowRef<number | null>(null)
  const swapping = shallowRef(false)

  // 换了一道错题：回到它的原题
  watch(
    () => toValue(originalId),
    () => (variantId.value = null),
  )

  const itemId = computed(() => variantId.value ?? toValue(originalId))

  /** 以原题为准出一道新题（已经在做同类题时再点，也是从原题出发，免得越换越偏）。 */
  async function swap() {
    const base = toValue(originalId)
    if (base === null || swapping.value) return
    swapping.value = true
    try {
      variantId.value = (await createVariant(base)).id
    } catch (error) {
      toast(errorMessage(error))
    } finally {
      swapping.value = false
    }
  }

  function backToOriginal() {
    variantId.value = null
  }

  return { itemId, isVariant: computed(() => variantId.value !== null), swapping, swap, backToOriginal }
}
