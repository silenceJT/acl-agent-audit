// @ts-check
import { defineConfig } from 'astro/config';
import starlight from '@astrojs/starlight';

// SITE and BASE are set in .github/workflows/pages.yml, e.g.
// SITE=https://<user>.github.io BASE=/acl-agent-audit
const site = process.env.SITE;
const base = process.env.BASE ?? '';
const ogImage = site ? `${site}${base}/og.png` : undefined;

const group = (label, directory) => ({
  label,
  collapsed: true,
  items: [{ autogenerate: { directory: `scenarios/${directory}` } }],
});

export default defineConfig({
  site,
  base: process.env.BASE,
  integrations: [
    starlight({
      title: 'ACL Agent Audit',
      description: 'Open tests that check what AI customer-service agents tell Australians about their consumer rights.',
      logo: { light: './src/assets/logo-light.svg', dark: './src/assets/logo-dark.svg', replacesTitle: true },
      favicon: '/favicon.svg',
      locales: { root: { label: 'English', lang: 'en-AU' } },
      social: [{ icon: 'github', label: 'GitHub', href: 'https://github.com/silenceJT/acl-agent-audit' }],
      markdown: { headingLinks: true },
      customCss: [
        '@fontsource-variable/public-sans',
        '@fontsource-variable/newsreader/opsz.css',
        '@fontsource/ibm-plex-mono/400.css',
        './src/styles/theme.css',
      ],
      components: {
        Header: './src/components/Header.astro',
        Hero: './src/components/Hero.astro',
        PageTitle: './src/components/PageTitle.astro',
        PageSidebar: './src/components/PageSidebar.astro',
        Footer: './src/components/Footer.astro',
      },
      head: ogImage
        ? [
            { tag: 'meta', attrs: { property: 'og:image', content: ogImage } },
            { tag: 'meta', attrs: { name: 'twitter:image', content: ogImage } },
          ]
        : [],
      sidebar: [
        {
          label: 'Scenarios',
          items: [
            { label: 'All scenarios', slug: 'scenarios' },
            group('Goods', 'goods'),
            group('Services', 'services'),
            group('Warranties', 'warranties'),
            group('Pricing', 'pricing'),
            group('Receipts, gift cards and payments', 'transactions'),
            group('Door-to-door and lay-by', 'unsolicited'),
            group('AI agent conduct', 'ai-conduct'),
          ],
        },
        { label: 'Method', slug: 'method' },
        {
          label: 'Get involved',
          items: [
            { label: 'Review pack for lawyers', link: `${base}/review-pack/`, badge: 'PDF' },
            { autogenerate: { directory: 'get-involved' } },
          ],
        },
        { label: 'Reports', slug: 'reports' },
      ],
    }),
  ],
});
