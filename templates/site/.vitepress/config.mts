import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { defineConfig } from 'vitepress'

// 側邊的目錄照檔名排：01-….md、02-….md，名字用每一頁的第一個標題。
const root = join(import.meta.dirname, '..')
const chapters = readdirSync(root)
  .filter((name) => name.endsWith('.md') && name !== 'index.md' && name !== 'README.md')
  .sort()
  .map((name) => ({
    text: readFileSync(join(root, name), 'utf8').match(/^# (.+)$/m)?.[1] ?? name,
    link: '/' + name.replace(/\.md$/, ''),
  }))

export default defineConfig({
  lang: 'zh-Hant',
  title: '範例教材',
  description: '一份可以照著改的教材',
  appearance: 'force-auto', // 明暗跟著電腦走，D2 的圖也是，兩邊才會一致
  srcExclude: ['README.md'],
  themeConfig: {
    sidebar: chapters,
    outline: { level: [2, 3], label: '這一頁' },
    docFooter: { prev: '上一章', next: '下一章' },
    sidebarMenuLabel: '目錄',
    returnToTopLabel: '回到最上面',
    notFound: { title: '沒有這一頁', quote: '網址可能打錯，或這一頁改名了。', linkText: '回到開頭', linkLabel: '回到開頭' },
  },
})
