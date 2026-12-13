import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { INPUT_CLASS } from '../account/Form'
import { useAnalytics, type AnalyticsReport, type AnalyticsRow } from './api'
import { AdminError, PageTitle } from './ui'

const PRESETS = [1, 7, 30, 90] as const
const KNOWN_VALUES = {
  filters: ['alcoholic', 'strength', 'tag', 'glass', 'method', 'difficulty', 'ingredient', 'sort'],
  devices: ['mobile', 'tablet', 'desktop'],
  age_gate: ['shown', 'confirmed', 'declined'],
  method: ['email', 'google'],
} as const satisfies Record<string, readonly string[]>
type Preset = (typeof PRESETS)[number] | 'custom'

/** YYYY-MM-DD по UTC: сервер считает дни по UTC. */
function utcDay(offset = 0): string {
  const date = new Date()
  date.setUTCDate(date.getUTCDate() + offset)
  return date.toISOString().slice(0, 10)
}

/** Статистика посещений (SPEC §4.10): своя, без cookie и сторонних сервисов. */
export function AnalyticsPage() {
  const { t, i18n } = useTranslation()
  const [preset, setPreset] = useState<Preset>(30)
  const [custom, setCustom] = useState({ from: utcDay(-29), to: utcDay() })
  const range = preset === 'custom' ? custom : { from: utcDay(1 - preset), to: utcDay() }
  const valid = Boolean(range.from && range.to && range.from <= range.to)
  const report = useAnalytics(range.from, range.to, valid)
  const ids = { from: useId(), to: useId() }
  const number = new Intl.NumberFormat(i18n.language)

  return (
    <section className="flex flex-col gap-6">
      <PageTitle>{t('admin.sections.analytics')}</PageTitle>
      <p className="text-sm text-muted">{t('admin.analytics.intro')}</p>

      <div className="flex flex-wrap items-end gap-3">
        <div role="group" aria-label={t('admin.analytics.period')} className="flex flex-wrap gap-2">
          {PRESETS.map((days) => (
            <button
              key={days}
              type="button"
              aria-pressed={preset === days}
              className={`btn ${preset === days ? 'btn-primary' : 'btn-secondary'} px-3 py-1 text-sm`}
              onClick={() => setPreset(days)}
            >
              {days === 1 ? t('admin.analytics.today') : t('admin.analytics.days', { count: days })}
            </button>
          ))}
          <button
            type="button"
            aria-pressed={preset === 'custom'}
            className={`btn ${preset === 'custom' ? 'btn-primary' : 'btn-secondary'} px-3 py-1 text-sm`}
            onClick={() => setPreset('custom')}
          >
            {t('admin.analytics.custom')}
          </button>
        </div>
        {preset === 'custom' && (
          <div className="flex flex-wrap items-end gap-2 text-sm">
            <label htmlFor={ids.from} className="flex flex-col gap-1">
              {t('admin.analytics.from')}
              <input
                id={ids.from}
                type="date"
                className={`${INPUT_CLASS} w-auto py-1`}
                value={custom.from}
                max={custom.to}
                onChange={(event) => setCustom({ ...custom, from: event.target.value })}
              />
            </label>
            <label htmlFor={ids.to} className="flex flex-col gap-1">
              {t('admin.analytics.to')}
              <input
                id={ids.to}
                type="date"
                className={`${INPUT_CLASS} w-auto py-1`}
                value={custom.to}
                min={custom.from}
                onChange={(event) => setCustom({ ...custom, to: event.target.value })}
              />
            </label>
          </div>
        )}
        {valid && (
          <a
            className="link ml-auto text-sm"
            href={`/api/v1/admin/analytics/export.csv?from=${range.from}&to=${range.to}`}
            download
          >
            {t('admin.analytics.export')}
          </a>
        )}
      </div>

      {!valid && (
        <p role="alert" className="text-sm text-warning">
          {t('admin.analytics.badPeriod')}
        </p>
      )}
      {valid && <AdminError error={report.error} />}
      {report.isPending && valid && <p className="text-muted">{t('common.loading')}</p>}
      {valid && report.data && <Report report={report.data} format={number.format} />}
    </section>
  )
}

function Report({ report, format }: { report: AnalyticsReport; format: (n: number) => string }) {
  const { t } = useTranslation()
  // Известные значения — словами; остальное (например, новый фильтр) — как есть.
  const label = (section: keyof typeof KNOWN_VALUES) => (value: string) =>
    (KNOWN_VALUES[section] as readonly string[]).includes(value)
      ? t(`admin.analytics.values.${section}.${value}` as never)
      : value
  return (
    <div className="flex flex-col gap-8">
      <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <Stat label={t('admin.analytics.visitors')} value={format(report.visitors)} />
        <Stat label={t('admin.analytics.pageviews')} value={format(report.pageviews)} />
        <Stat label={t('admin.analytics.perVisitor')} value={format(report.pages_per_visitor)} />
        <Stat
          label={t('admin.analytics.matches')}
          value={`${format(report.matches)} / ${format(report.empty_matches)}`}
          hint={t('admin.analytics.matchesHint')}
        />
      </dl>
      <p className="-mt-6 text-xs text-muted">{t('admin.analytics.visitorsHint')}</p>

      <div className="grid gap-6 lg:grid-cols-2">
        <DailyBars
          title={t('admin.analytics.visitorsByDay')}
          days={report.days.map((day) => ({ day: day.day, value: day.visitors }))}
          format={format}
        />
        <DailyBars
          title={t('admin.analytics.pageviewsByDay')}
          days={report.days.map((day) => ({ day: day.day, value: day.pageviews }))}
          format={format}
        />
      </div>

      <div className="grid gap-6 md:grid-cols-2 xl:grid-cols-3">
        <Ranked title={t('admin.analytics.pages')} rows={report.pages} format={format} />
        <Ranked title={t('admin.analytics.cocktails')} rows={report.cocktails} format={format} />
        <Ranked
          title={t('admin.analytics.ingredients')}
          rows={report.ingredients}
          format={format}
        />
        <Ranked title={t('admin.analytics.searches')} rows={report.searches} format={format} />
        <Ranked
          title={t('admin.analytics.emptySearches')}
          hint={t('admin.analytics.emptySearchesHint')}
          rows={report.empty_searches}
          format={format}
        />
        <Ranked
          title={t('admin.analytics.filters')}
          rows={report.filters}
          format={format}
          label={label('filters')}
        />
        <Ranked
          title={t('admin.analytics.barIngredients')}
          rows={report.bar_ingredients}
          format={format}
        />
        <Ranked title={t('admin.analytics.referrers')} rows={report.referrers} format={format} />
        <Ranked title="utm_source" rows={report.utm_sources} format={format} />
        <Ranked title="utm_medium" rows={report.utm_mediums} format={format} />
        <Ranked title="utm_campaign" rows={report.utm_campaigns} format={format} />
        <Ranked title={t('admin.analytics.locales')} rows={report.locales} format={format} />
        <Ranked
          title={t('admin.analytics.devices')}
          rows={report.devices}
          format={format}
          label={label('devices')}
        />
        <Ranked title={t('admin.analytics.browsers')} rows={report.browsers} format={format} />
        <Ranked title={t('admin.analytics.systems')} rows={report.systems} format={format} />
        <Ranked title={t('admin.analytics.countries')} rows={report.countries} format={format} />
        <Ranked
          title={t('admin.analytics.ageGate')}
          hint={t('admin.analytics.ageGateHint')}
          rows={report.age_gate}
          format={format}
          label={label('age_gate')}
        />
        <Ranked
          title={t('admin.analytics.signups')}
          rows={report.signups}
          format={format}
          label={label('method')}
        />
        <Ranked
          title={t('admin.analytics.logins')}
          rows={report.logins}
          format={format}
          label={label('method')}
        />
      </div>
    </div>
  )
}

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-lg border border-border bg-surface p-4">
      <dt className="text-sm text-muted">{label}</dt>
      <dd className="mt-1 text-2xl font-semibold tabular-nums">{value}</dd>
      {hint && <dd className="mt-1 text-xs text-muted">{hint}</dd>}
    </div>
  )
}

const CHART = { width: 600, height: 160, top: 8, bottom: 20 }

/**
 * Столбики по дням для одной величины (два графика рядом, а не две оси на одном).
 * Подсказка — по наведению мыши; с клавиатуры и для чтения с экрана — та же таблица
 * под спойлером.
 */
function DailyBars({
  title,
  days,
  format,
}: {
  title: string
  days: { day: string; value: number }[]
  format: (n: number) => string
}) {
  const { t, i18n } = useTranslation()
  const [active, setActive] = useState<number | null>(null)
  const max = Math.max(1, ...days.map((day) => day.value))
  const plot = CHART.height - CHART.top - CHART.bottom
  const step = CHART.width / Math.max(days.length, 1)
  const gap = Math.min(2, step / 4)
  const dayLabel = (iso: string) =>
    new Date(`${iso}T00:00:00Z`).toLocaleDateString(i18n.language, {
      day: 'numeric',
      month: 'short',
      timeZone: 'UTC',
    })
  const current = active === null ? null : days[active]

  return (
    <figure className="flex flex-col gap-2 rounded-lg border border-border bg-surface p-4">
      <figcaption className="flex items-baseline justify-between gap-2 text-sm font-semibold">
        {title}
        <span className="text-xs font-normal text-muted tabular-nums">
          {current
            ? `${dayLabel(current.day)}: ${format(current.value)}`
            : t('admin.analytics.max', { value: format(max) })}
        </span>
      </figcaption>
      <svg
        viewBox={`0 0 ${CHART.width} ${CHART.height}`}
        className="h-40 w-full"
        role="img"
        aria-label={title}
        onMouseLeave={() => setActive(null)}
      >
        <line
          x1={0}
          x2={CHART.width}
          y1={CHART.top + plot}
          y2={CHART.top + plot}
          className="stroke-border"
          strokeWidth={1}
        />
        {days.map((day, index) => {
          const height = (day.value / max) * plot
          const x = index * step + gap / 2
          const width = Math.max(step - gap, 1)
          return (
            <g key={day.day} onMouseEnter={() => setActive(index)}>
              {/* Цель наведения — вся колонка, а не только столбик. */}
              <rect x={index * step} y={0} width={step} height={CHART.height} fill="transparent" />
              {day.value > 0 && (
                <rect
                  x={x}
                  y={CHART.top + plot - height}
                  width={width}
                  height={height}
                  rx={Math.min(4, width / 2)}
                  className={active === index ? 'fill-text' : 'fill-accent'}
                />
              )}
            </g>
          )
        })}
        {days.length > 0 && (
          <>
            <text x={0} y={CHART.height - 4} className="fill-muted text-[11px]">
              {dayLabel(days[0].day)}
            </text>
            {days.length > 1 && (
              <text
                x={CHART.width}
                y={CHART.height - 4}
                textAnchor="end"
                className="fill-muted text-[11px]"
              >
                {dayLabel(days[days.length - 1].day)}
              </text>
            )}
          </>
        )}
      </svg>
      <details className="text-sm">
        <summary className="cursor-pointer text-muted">{t('admin.analytics.table')}</summary>
        <table className="mt-2 w-full text-left">
          <thead className="sr-only">
            <tr>
              <th scope="col">{t('admin.analytics.day')}</th>
              <th scope="col">{title}</th>
            </tr>
          </thead>
          <tbody>
            {days.map((day) => (
              <tr key={day.day} className="border-t border-border">
                <td className="py-1">{dayLabel(day.day)}</td>
                <td className="py-1 text-right tabular-nums">{format(day.value)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  )
}

/** Топ значений с полосой величины (один оттенок: это размер, а не категории). */
function Ranked({
  title,
  hint,
  rows,
  format,
  label = (value) => value,
}: {
  title: string
  hint?: string
  rows: AnalyticsRow[]
  format: (n: number) => string
  label?: (value: string) => string
}) {
  const { t } = useTranslation()
  const max = Math.max(1, ...rows.map((row) => row.count))
  return (
    <section className="flex flex-col gap-2 rounded-lg border border-border bg-surface p-4">
      <h2 className="text-sm font-semibold">{title}</h2>
      {hint && <p className="text-xs text-muted">{hint}</p>}
      {rows.length === 0 ? (
        <p className="text-sm text-muted">{t('admin.analytics.noData')}</p>
      ) : (
        <ol className="flex flex-col gap-1 text-sm">
          {rows.map((row) => (
            <li key={row.value} className="relative flex justify-between gap-3 px-1 py-0.5">
              <span
                aria-hidden="true"
                className="absolute inset-y-0 left-0 rounded bg-accent/15"
                style={{ width: `${(row.count / max) * 100}%` }}
              />
              <span className="relative truncate" title={row.value}>
                {label(row.value || '—')}
              </span>
              <span className="relative tabular-nums">{format(row.count)}</span>
            </li>
          ))}
        </ol>
      )}
    </section>
  )
}
