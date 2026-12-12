import { useState } from 'react'
import { useTranslation } from 'react-i18next'

interface Props {
  src: string | null
  alt: string
  className?: string
  /** Для фото ингредиентов на прозрачном фоне — вписать, а не обрезать. */
  fit?: 'cover' | 'contain'
}

/** Картинка с ленивой загрузкой и заглушкой, если фото нет или не загрузилось. */
export function Picture({ src, alt, className = '', fit = 'cover' }: Props) {
  const { t } = useTranslation()
  const [failed, setFailed] = useState<string | null>(null)

  if (!src || failed === src) {
    return (
      <div
        // Пустой alt — картинка декоративная (название рядом), заглушку тоже скрываем.
        {...(alt
          ? { role: 'img', 'aria-label': `${alt}. ${t('common.noImage')}` }
          : { 'aria-hidden': true })}
        className={`flex items-center justify-center bg-border/40 text-muted ${className}`}
      >
        <svg viewBox="0 0 24 24" className="size-1/3 max-h-12 max-w-12" aria-hidden="true">
          <path
            d="M5 4h14l-6 8v6l3 2H8l3-2v-6z"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.4"
            strokeLinejoin="round"
          />
        </svg>
      </div>
    )
  }
  return (
    <img
      src={src}
      alt={alt}
      loading="lazy"
      decoding="async"
      referrerPolicy="no-referrer"
      onError={() => setFailed(src)}
      className={`${fit === 'contain' ? 'object-contain' : 'object-cover'} ${className}`}
    />
  )
}
