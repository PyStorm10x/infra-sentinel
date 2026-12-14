/**
 * Индикатор загрузки.
 *
 * SVG-спиннер без внешних зависимостей: не требует ни библиотек иконок,
 * ни изображений. Анимация описана в index.css (@keyframes spin).
 *
 * role="status" и aria-live нужны для скринридеров: незрячий пользователь
 * услышит, что идёт загрузка, а не останется в тишине.
 */
interface SpinnerProps {
  /** Подпись под спиннером. */
  label?: string;
}

export function Spinner({ label }: SpinnerProps) {
  return (
    <div role="status" aria-live="polite" style={{ textAlign: 'center', padding: '40px' }}>
      <svg
        width="32"
        height="32"
        viewBox="0 0 32 32"
        aria-hidden="true"
        style={{ animation: 'spin 1s linear infinite' }}
      >
        <circle
          cx="16"
          cy="16"
          r="13"
          fill="none"
          stroke="#e3e6e8"
          strokeWidth="4"
        />
        <path
          d="M16 3 a13 13 0 0 1 13 13"
          fill="none"
          stroke="#0052cc"
          strokeWidth="4"
          strokeLinecap="round"
        />
      </svg>
      {label && <p style={{ color: '#666', fontSize: 14, marginTop: 12 }}>{label}</p>}
    </div>
  );
}