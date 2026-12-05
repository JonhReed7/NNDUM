const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL?.trim() || '/api').replace(/\/+$/, '');

const AUTH_STORAGE_KEY = 'devpulse.auth';
const AUTH_STORAGES = ['sessionStorage', 'localStorage'];
export const SESSION_EXPIRED_EVENT = 'devpulse:session-expired';

let tabSession;

function isAuthSession(data) {
  return typeof data?.access_token === 'string' && data.access_token.trim() !== '' &&
    typeof data.user?.id === 'string' && data.user.id.trim() !== '' &&
    [data.token_type, data.user.email, data.user.first_name, data.user.last_name, data.user.username].every(
      (value) => value == null || typeof value === 'string',
    );
}

function isExpiredToken(token) {
  const parts = token.split('.');
  if (parts.length !== 3) return false;

  try {
    const payload = JSON.parse(atob(parts[1].replace(/-/g, '+').replace(/_/g, '/')));
    return typeof payload?.exp === 'number' && payload.exp * 1000 <= Date.now();
  } catch {
    return false;
  }
}

function getErrorMessage(action, status, detail) {
  if (status === 503 && action.endsWith('/url') && detail === 'OAuth provider is not configured') {
    return 'Вход через этот сервис не настроен.';
  }
  if (status === 409 && action.endsWith('/callback')) {
    return detail === 'Sign in to your account and connect this provider in profile settings'
      ? 'Войдите в существующий аккаунт и подключите этот сервис в настройках профиля.'
      : 'Этот способ входа уже связан с аккаунтом.';
  }
  if (status >= 500) return 'Сервис временно недоступен. Попробуйте позже.';
  if (action.endsWith('/url')) return 'Не удалось начать вход через OAuth. Попробуйте ещё раз.';
  if (action.endsWith('/callback')) return 'Не удалось подтвердить вход через OAuth. Начните вход заново.';
  if (status === 401 && action === 'login') return 'Неверный адрес электронной почты или пароль.';
  if (action === 'register' && status === 400 && detail === 'User with this email already exists') {
    return 'Аккаунт с таким адресом электронной почты уже существует.';
  }
  if (status === 422) return 'Проверьте введённые данные.';

  return action === 'login'
    ? 'Не удалось войти. Попробуйте ещё раз.'
    : 'Не удалось зарегистрироваться. Попробуйте ещё раз.';
}

async function requestAuthData(action, options, query = '') {
  let response;
  let data;

  try {
    response = await fetch(`${API_BASE_URL}/auth/${action}${query}`, options);
    data = await response.json().catch((error) => {
      if (error instanceof SyntaxError) return null;
      throw error;
    });
  } catch (error) {
    if (options.signal?.aborted || error?.name === 'AbortError') throw error;
    throw new Error('Не удалось связаться с сервером. Проверьте подключение и попробуйте ещё раз.');
  }

  if (!response.ok) {
    throw new Error(getErrorMessage(action, response.status, data?.detail));
  }

  return data;
}

async function requestAuth(action, credentials, signal, authorization = {}) {
  const data = await requestAuthData(action, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...authorization },
    body: JSON.stringify(credentials),
    signal,
  });

  if (!isAuthSession(data)) {
    throw new Error('Сервер вернул неполные данные для входа. Попробуйте ещё раз.');
  }

  const { id, email, first_name, last_name, username, has_github_connected, has_google_connected } = data.user;
  return {
    access_token: data.access_token,
    token_type: data.token_type ?? 'bearer',
    user: { id, email, first_name, last_name, username, has_github_connected, has_google_connected },
  };
}

export function login(credentials, signal) {
  return requestAuth('login', credentials, signal);
}

export function register(credentials, signal) {
  return requestAuth('register', credentials, signal);
}

function oauthAction(provider, action) {
  if (provider !== 'github' && provider !== 'google') {
    throw new Error('Этот способ входа недоступен.');
  }
  return `${provider}/${action}`;
}

function linkAuthorization(link) {
  if (!link) return {};
  const token = getAuthSession()?.access_token;
  if (!token) throw new Error('Войдите в аккаунт, чтобы подключить этот способ входа.');
  return { Authorization: `Bearer ${token}` };
}

export async function getOAuthUrl(provider, signal, link) {
  const data = await requestAuthData(oauthAction(provider, 'url'), {
    redirect: 'error', signal, headers: linkAuthorization(link),
  }, link ? '?link=true' : '');
  return data?.url;
}

export async function completeOAuth({ provider, code, state, mode }, signal) {
  return requestAuth(oauthAction(provider, 'callback'), { code, state }, signal, linkAuthorization(mode === 'link'));
}

export function isAuthSessionRemembered() {
  try {
    const saved = JSON.parse(window.localStorage.getItem(AUTH_STORAGE_KEY));
    return Boolean(saved?.access_token && saved.access_token === getAuthSession()?.access_token);
  } catch {
    return false;
  }
}

export function getAuthSession() {
  if (tabSession !== undefined) {
    return tabSession && !isExpiredToken(tabSession.access_token) ? tabSession : null;
  }

  for (const storageName of AUTH_STORAGES) {
    try {
      const session = JSON.parse(window[storageName].getItem(AUTH_STORAGE_KEY));
      if (isAuthSession(session) && !isExpiredToken(session.access_token)) return session;
    } catch {
      continue;
    }
  }

  return null;
}

export function saveAuthSession(session, remember = false) {
  clearAuthSession();
  tabSession = session;
  const storageName = remember ? 'localStorage' : 'sessionStorage';

  try {
    window[storageName].setItem(AUTH_STORAGE_KEY, JSON.stringify(session));
  } catch {
    // Keep the session in this tab when browser storage is unavailable.
  }
}

export function clearAuthSession() {
  tabSession = null;

  for (const storageName of AUTH_STORAGES) {
    try {
      window[storageName].removeItem(AUTH_STORAGE_KEY);
    } catch {
      continue;
    }
  }
}

const workspaceErrors = {
  'Team not found': 'Команда не найдена.',
  'Project not found': 'Проект не найден.',
  'Sprint not found for project': 'Спринт не найден в выбранном проекте.',
  'Analysis not found': 'Анализ не найден.',
  'Analysis task not found': 'Анализ не найден.',
  'User not found': 'Пользователь не найден. Проверьте ID аккаунта.',
  'Team member not found': 'Участник команды не найден.',
  'Member not found': 'Участник команды не найден.',
  'User is already a team member': 'Пользователь уже состоит в команде.',
};

function workspaceError(status, detail) {
  if (status === 401) return 'Сессия истекла. Войдите снова.';
  if (status === 403) return 'У вас нет прав на это действие.';
  if (typeof detail === 'string') {
    if (Object.hasOwn(workspaceErrors, detail)) return workspaceErrors[detail];
    if (/[а-яё]/i.test(detail)) return detail;
  }
  if (status === 422) {
    const repositoryError = Array.isArray(detail) && detail.find((item) => item.loc?.at(-1) === 'repo_url');
    return repositoryError
      ? 'Укажите HTTPS-ссылку на репозиторий GitHub, GitLab или Bitbucket.'
      : 'Проверьте значения полей формы.';
  }
  if (status === 404) return 'Запрошенные данные не найдены.';
  if (status === 409) return 'Действие недоступно для текущего состояния записи. Обновите страницу.';
  if (status >= 500) return 'Сервис временно недоступен. Попробуйте позже.';
  return 'Не удалось выполнить запрос. Попробуйте ещё раз.';
}

async function request(path, { method = 'GET', payload, signal } = {}) {
  const token = getAuthSession()?.access_token;
  if (!token) {
    window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT));
    throw new Error(workspaceError(401));
  }

  let response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers: {
        Authorization: `Bearer ${token}`,
        ...(payload !== undefined && { 'Content-Type': 'application/json' }),
      },
      body: payload === undefined ? undefined : JSON.stringify(payload),
      redirect: 'error',
      signal,
    });
  } catch (error) {
    if (signal?.aborted || error?.name === 'AbortError') throw error;
    throw new Error('Не удалось связаться с сервером. Проверьте подключение и попробуйте ещё раз.');
  }

  if (response.status === 204) return null;
  const data = await response.json().catch(() => {
    signal?.throwIfAborted();
    return null;
  });
  if (response.ok && data !== null) return data;

  if (response.status === 401 && getAuthSession()?.access_token === token) {
    window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT));
  }
  throw new Error(workspaceError(response.status, data?.detail));
}

function pathFor(collection, id) {
  return `/${collection}/${encodeURIComponent(id)}`;
}

function withQuery(path, values) {
  const params = new URLSearchParams();
  for (const [name, value] of Object.entries(values)) {
    if (value !== undefined && value !== null && value !== '') params.set(name, value);
  }
  return params.size ? `${path}?${params}` : path;
}

async function listAll(path, signal) {
  const limit = 100;
  const items = [];
  for (let offset = 0; ; offset += limit) {
    const page = await request(withQuery(path, { limit, offset }), { signal });
    if (!Array.isArray(page)) throw new Error('Сервер вернул неполные данные.');
    items.push(...page);
    if (page.length < limit) return items;
  }
}

export const getProfile = (signal) => request('/users/me', { signal });
export const updateProfile = (payload, signal) => request('/users/me', { method: 'PATCH', payload, signal });

export const listTeams = (signal) => listAll('/teams', signal);
export const createTeam = (payload, signal) => request('/teams', { method: 'POST', payload, signal });
export const getTeam = (id, signal) => request(pathFor('teams', id), { signal });
export const updateTeam = (id, payload, signal) => request(pathFor('teams', id), { method: 'PATCH', payload, signal });
export const deleteTeam = (id, signal) => request(pathFor('teams', id), { method: 'DELETE', signal });

const membersPath = (teamId) => `${pathFor('teams', teamId)}/members`;
const memberPath = (teamId, userId) => `${membersPath(teamId)}/${encodeURIComponent(userId)}`;
export const listTeamMembers = (teamId, signal) => request(membersPath(teamId), { signal });
export const addTeamMember = (teamId, payload, signal) => request(membersPath(teamId), { method: 'POST', payload, signal });
export const updateTeamMember = (teamId, userId, payload, signal) => request(memberPath(teamId, userId), { method: 'PATCH', payload, signal });
export const removeTeamMember = (teamId, userId, signal) => request(memberPath(teamId, userId), { method: 'DELETE', signal });

export const listProjects = (signal) => listAll('/projects', signal);
export const createProject = (payload, signal) => request('/projects', { method: 'POST', payload, signal });
export const getProject = (id, signal) => request(pathFor('projects', id), { signal });
export const updateProject = (id, payload, signal) => request(pathFor('projects', id), { method: 'PATCH', payload, signal });
export const deleteProject = (id, signal) => request(pathFor('projects', id), { method: 'DELETE', signal });

const sprintsPath = (projectId) => `${pathFor('projects', projectId)}/sprints`;
export const listProjectSprints = (projectId, signal) => request(sprintsPath(projectId), { signal });
export const createProjectSprint = (projectId, payload, signal) => request(sprintsPath(projectId), { method: 'POST', payload, signal });

export const listAnalyses = (query = {}, signal) => request(withQuery('/analyses', query), { signal });
export const startAnalysis = (payload, signal) => request('/analyses/', { method: 'POST', payload, signal });
export const getAnalysis = (id, signal) => request(pathFor('analyses', id), { signal });
export const retryAnalysis = (id, signal) => request(`${pathFor('analyses', id)}/retry`, { method: 'POST', signal });
export const saveAnalysisAsProject = (id, payload, signal) => request(`${pathFor('analyses', id)}/save-as-project`, { method: 'POST', payload, signal });
