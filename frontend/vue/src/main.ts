import { createApp } from 'vue'
import App from './App.vue'
import Storefront from './Storefront.vue'
import './style.css'
import './storefront.css'
const isAdmin = window.location.pathname.startsWith('/admin')
document.title = isAdmin ? '栖禾 Heri · 运营管理后台' : '栖禾 Heri · 网页商城'
createApp(isAdmin ? App : Storefront).mount('#app')
