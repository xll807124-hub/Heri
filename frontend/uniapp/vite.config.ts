import { defineConfig } from 'vite'
import uniModule from '@dcloudio/vite-plugin-uni'

// 当前 DCloud 包经 ESM 加载时会多包一层 default。
const uni = (uniModule as unknown as { default?: typeof uniModule }).default ?? uniModule
export default defineConfig({
  plugins: [uni()],
  server: { proxy: { '/api': { target: 'http://127.0.0.1:8080', changeOrigin: true } } }
})
