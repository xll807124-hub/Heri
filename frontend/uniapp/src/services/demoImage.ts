const DEMO_IMAGE_URL = 'https://images.example.test/local-demo.jpg'

export function displayImage(url: string | null | undefined): string {
  if (import.meta.env.DEV && url === DEMO_IMAGE_URL) return '/static/demo/showcase-vase.png'
  if (import.meta.env.DEV && url?.startsWith('https://images.example.test/showcase-')) return `/static/demo/${url.split('/').pop()?.replace('.jpg', '.png')}`
  return url || ''
}
