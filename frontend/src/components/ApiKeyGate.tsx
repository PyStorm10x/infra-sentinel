import { useState } from 'react';

/**
 * Форма ввода админского ключа.
 *
 * Показывается не как обёртка страницы (чтение публичное), а как реакция
 * на 401 от мутации: пользователь нажимает «Принять», бэкенд отвечает 401,
 * страница открывает форму. Ключ хранится в localStorage и подставляется
 * в заголовки request-интерцептором из services/api.
 */
export function ApiKeyGate({ onDone }: { onDone: () => void }) {
  const [key, setKey] = useState('');

  const submit = () => {
    const trimmed = key.trim();
    if (!trimmed) return;
    localStorage.setItem('admin_api_key', trimmed);
    onDone();
  };

  return (
    <div style={{ padding: 20, textAlign: 'center', margin: '20px auto', maxWidth: 420, border: '1px solid #e3e6e8', borderRadius: 6 }}>
      <h2>API ключ администратора</h2>
      <p>Для этого действия требуется административный ключ</p>
      <input
        type="password"
        value={key}
        onChange={(e) => setKey(e.target.value)}
        onKeyDown={(e) => e.key === 'Enter' && submit()}
        placeholder="X-API-Key"
        style={{ padding: 8, fontSize: 14, width: '100%' }}
      />
      <button type="button" onClick={submit} style={{ padding: '8px 16px', marginTop: 10 }}>
        Подтвердить
      </button>
    </div>
  );
}
