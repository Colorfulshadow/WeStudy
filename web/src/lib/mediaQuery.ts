import { onBeforeUnmount, shallowRef } from 'vue'

/** 跟着媒体查询变的布尔值，例如 useMediaQuery('(min-width: 1024px)')。 */
export function useMediaQuery(query: string) {
  const list = window.matchMedia(query)
  const matches = shallowRef(list.matches)
  const update = () => (matches.value = list.matches)
  list.addEventListener('change', update)
  onBeforeUnmount(() => list.removeEventListener('change', update))
  return matches
}
