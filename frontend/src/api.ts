import axios from 'axios';

const api = axios.create({
  baseURL: '/api/v1', // относительный путь: запрос идёт на тот же origin, через nginx
  timeout: 10000,
});

// Request-интерцептор: ключ читается на КАЖДОМ запросе, поэтому
// ключ, введённый после загрузки страницы, сразу попадает в заголовки.
api.interceptors.request.use((config) => {
  const key = localStorage.getItem('admin_api_key');
  if (key) config.headers.set('X-API-Key', key);
  return config;
});

// Response-интерцептор: 401 — сбрасываем ключ, чтобы форма запроса ключа
// появилась снова. Важно: НЕ разворачиваем response.data здесь —
// существующие страницы везде пишут response.data, распаковка их сломает.
api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      localStorage.removeItem('admin_api_key');
    }
    return Promise.reject(error);
  }
);

export default api;
