export type MainPage = 'index' | 'catalog' | 'cart' | 'profile'
const paths: Record<MainPage, string> = {
  index: '/pages/index/index',
  catalog: '/pages/catalog/index',
  cart: '/pages/cart/index',
  profile: '/pages/profile/index'
}
export function openMainPage(page: MainPage) {
  return uni.reLaunch({ url: paths[page] })
}
