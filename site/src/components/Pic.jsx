// A product picture: AVIF first, WebP for older browsers, sized for the slot it fills.
// `name` is a file family in public/shots (name-<width>.avif|webp); `dark` adds the dark
// variant for people whose system is in dark mode. Width and height are the picture's own,
// so the space is held before it loads and nothing shifts.

function set(name, widths, ext) {
  return widths.map(w => `/shots/${name}-${w}.${ext} ${w}w`).join(', ')
}

export default function Pic({ name, dark, widths, width, height, sizes, alt, priority = false, className, imgClassName }) {
  const largest = widths[widths.length - 1]
  return (
    <picture className={className}>
      {dark && <source type="image/avif" media="(prefers-color-scheme: dark)" srcSet={set(dark, widths, 'avif')} sizes={sizes} />}
      {dark && <source type="image/webp" media="(prefers-color-scheme: dark)" srcSet={set(dark, widths, 'webp')} sizes={sizes} />}
      <source type="image/avif" srcSet={set(name, widths, 'avif')} sizes={sizes} />
      <img className={imgClassName} src={`/shots/${name}-${largest}.webp`} srcSet={set(name, widths, 'webp')} sizes={sizes}
           width={width} height={height} alt={alt} decoding="async"
           loading={priority ? 'eager' : 'lazy'} fetchPriority={priority ? 'high' : 'auto'} />
    </picture>
  )
}
