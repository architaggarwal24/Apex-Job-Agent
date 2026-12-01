// next.config.mjs - the site is a static export (out/): host it anywhere (Vercel, Netlify,
// GitHub Pages, Cloudflare Pages). Sign-in runs in the browser against Supabase.
export default { output: 'export', trailingSlash: true, images: { unoptimized: true } }
