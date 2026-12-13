import { useId, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { adminApi, useAdminMutation } from './api'
import { INPUT_CLASS } from '../account/Form'
import { AdminError } from './ui'

const MAX_UPLOAD_BYTES = 5 * 1024 * 1024

/** Фото: адрес (TheCocktailDB или загруженное) и загрузка своего файла. */
export function ImageField({
  value,
  onChange,
}: {
  value: string
  onChange: (url: string) => void
}) {
  const { t } = useTranslation()
  const id = useId()
  const fileRef = useRef<HTMLInputElement>(null)
  const [tooLarge, setTooLarge] = useState(false)
  const upload = useAdminMutation(adminApi.upload, { changesContent: false })

  return (
    <div className="flex flex-col gap-2">
      <label htmlFor={id} className="text-sm font-medium">
        {t('admin.image')}
      </label>
      <div className="flex flex-wrap items-start gap-3">
        {value && (
          <img
            src={value}
            alt=""
            className="h-20 w-20 rounded-xl border border-border object-cover"
          />
        )}
        <div className="flex min-w-60 flex-1 flex-col gap-2">
          <input
            id={id}
            className={INPUT_CLASS}
            value={value}
            maxLength={500}
            placeholder="https://www.thecocktaildb.com/images/…"
            onChange={(event) => onChange(event.target.value.trim())}
          />
          <div className="flex flex-wrap items-center gap-2">
            <input
              ref={fileRef}
              type="file"
              accept="image/jpeg,image/png,image/webp"
              aria-label={t('admin.upload')}
              className="text-sm"
              onChange={(event) => {
                const file = event.target.files?.[0]
                if (!file) return
                upload.reset()
                setTooLarge(false)
                // Тот же лимит, что на сервере: не отправлять зря 20 МБ ради отказа.
                if (file.size > MAX_UPLOAD_BYTES) {
                  setTooLarge(true)
                  event.target.value = ''
                  return
                }
                upload.mutate(file, {
                  onSuccess: ({ url }) => onChange(url),
                  onSettled: () => {
                    if (fileRef.current) fileRef.current.value = ''
                  },
                })
              }}
            />
            {upload.isPending && <span className="text-sm text-muted">{t('admin.uploading')}</span>}
            {value && (
              <button type="button" className="link text-sm" onClick={() => onChange('')}>
                {t('admin.removeImage')}
              </button>
            )}
          </div>
          <p className="text-xs text-muted">{t('admin.imageHint')}</p>
          {tooLarge && (
            <p role="alert" className="text-sm text-warning">
              {t('admin.errors.too_large')}
            </p>
          )}
          <AdminError error={upload.error} />
        </div>
      </div>
    </div>
  )
}
