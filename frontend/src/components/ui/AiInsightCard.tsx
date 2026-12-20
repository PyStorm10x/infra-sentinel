import { useEffect, useState } from 'react'
import { S } from '../../i18n/strings'
import { formatDate } from '../../lib/format'
import { askAiSituation } from '../../services/api'
import type { AiScope, AiSituationResponse } from '../../services/api'
import { Card } from './Card'
import styles from '../../styles/app.module.css'

/**
 * Карточка AI-сводки ситуации. Запрос к LLM выполняется ТОЛЬКО по нажатию
 * кнопки — никаких фоновых или периодических вызовов, токены не расходуются
 * на регулярной основе.
 */
export function AiInsightCard({
  scope,
  hours,
  title,
  hint,
}: {
  scope: AiScope
  hours: number
  title: string
  hint: string
}) {
  const [result, setResult] = useState<AiSituationResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  // При смене периода или фокуса старый ответ становится неактуальным.
  useEffect(() => {
    setResult(null)
    setError('')
  }, [scope, hours])

  const run = async () => {
    if (loading) return
    setLoading(true)
    setError('')
    try {
      setResult(await askAiSituation({ scope, hours }))
    } catch {
      setError(S.aiError)
    } finally {
      setLoading(false)
    }
  }

  return (
    <Card title={title}>
      <div className={styles.aiCard}>
        <div className={styles.aiHeader}>
          <div className={styles.aiHeaderText}>
            <span className={styles.aiBadge}>AI · GigaChat-2</span>
            <span className={styles.aiHint}>{hint}</span>
          </div>
          <button
            type="button"
            className={`${styles.button} ${styles.buttonPrimary}`}
            onClick={() => void run()}
            disabled={loading}
          >
            {loading ? S.aiThinking : result ? S.aiRefresh : S.aiAsk}
          </button>
        </div>

        {error && <div className={styles.aiError}>{error}</div>}

        {loading && (
          <div className={styles.aiLoading}>
            <span className={styles.aiSpinner} aria-hidden="true" />
            {S.aiThinking}
          </div>
        )}

        {!loading && result && (
          <div className={styles.aiResult}>
            <div className={styles.aiAnswer}>{result.answer}</div>
            <div className={styles.aiMeta}>
              <span>
                {S.aiGenerated}: {formatDate(result.generated_at)}
              </span>
              <span>·</span>
              <span>
                {S.aiPeriod}: {result.hours} {S.aiHours}
              </span>
              <span>·</span>
              <span>{result.model}</span>
              {result.sources.length > 0 && (
                <>
                  <span>·</span>
                  <span>
                    {S.aiSources}: {result.sources.join(', ')}
                  </span>
                </>
              )}
            </div>
          </div>
        )}

        {!loading && !result && !error && (
          <div className={styles.aiIdle}>{S.aiIdleHint}</div>
        )}
      </div>
    </Card>
  )
}
