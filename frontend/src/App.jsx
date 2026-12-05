import { useCallback, useEffect, useRef, useState } from 'react';
import { LoginPage } from './pages/LoginPage.jsx';
import { RegisterPage } from './pages/RegisterPage.jsx';
import { WorkspaceApp } from './WorkspaceApp.jsx';
import {
  SESSION_EXPIRED_EVENT, clearAuthSession, getAuthSession, login, register, saveAuthSession,
} from './services/api.js';
import { completeOAuth } from './services/oauth.js';

const titles = {
  login: 'Вход',
  register: 'Регистрация',
  home: 'Главная',
  team: 'Команда',
  project: 'Проект',
  analysis: 'Новый анализ',
  dashboard: 'Дашборд',
  report: 'Отчёт',
  methodology: 'Методика расчёта',
};

function getRoute() {
  const location = window.location.hash.startsWith('#/')
    ? window.location.hash.slice(1)
    : `${window.location.pathname}${window.location.search}`;
  const [path, search = ''] = location.split('?');
  const name = path.replace(/^\/|\/$/g, '');
  return { name: Object.hasOwn(titles, name) ? name : 'home', search };
}

function navigate(path) {
  window.location.hash = `#/${path}`;
}

export function App({ oauthCallback }) {
  const [route, setRoute] = useState(getRoute);
  const [session, setSession] = useState(getAuthSession);
  const [demo, setDemo] = useState(false);
  const [sessionError, setSessionError] = useState('');
  const [callbackError, setCallbackError] = useState(oauthCallback?.error);
  const [callbackPending, setCallbackPending] = useState(Boolean(oauthCallback?.code));
  const [linked, setLinked] = useState(false);
  const oauthExchange = useRef(null);
  const page = !session && !demo && route.name !== 'register' ? 'login' : route.name;

  const finishAuth = useCallback((nextSession, remember) => {
    saveAuthSession(nextSession, remember);
    setSession(nextSession);
    setDemo(false);
    setSessionError('');
    if (['login', 'register'].includes(getRoute().name)) navigate('home');
  }, []);

  useEffect(() => {
    function updateRoute() {
      setRoute(getRoute());
    }
    function expireSession() {
      clearAuthSession();
      setSession(null);
      setSessionError('Сессия истекла. Войдите снова.');
    }
    window.addEventListener('hashchange', updateRoute);
    window.addEventListener('popstate', updateRoute);
    window.addEventListener(SESSION_EXPIRED_EVENT, expireSession);
    return () => {
      window.removeEventListener('hashchange', updateRoute);
      window.removeEventListener('popstate', updateRoute);
      window.removeEventListener(SESSION_EXPIRED_EVENT, expireSession);
    };
  }, []);

  useEffect(() => {
    document.title = `${titles[page]} — DevPulse`;
    if (page === 'login' || page === 'register') window.scrollTo(0, 0);
  }, [page]);

  useEffect(() => {
    if (!oauthCallback?.code) return;
    // The provider code is single-use, including during StrictMode's second effect setup.
    oauthExchange.current ??= completeOAuth(oauthCallback);
    let active = true;
    async function finishCallback() {
      try {
        const nextSession = await oauthExchange.current;
        if (active) {
          finishAuth(nextSession, oauthCallback.remember);
          if (oauthCallback.mode === 'link') setLinked(true);
        }
      } catch (error) {
        if (active) setCallbackError(error.message);
      } finally {
        if (active) setCallbackPending(false);
      }
    }
    finishCallback();
    return () => { active = false; };
  }, [oauthCallback, finishAuth]);

  async function handleLogin(formData, signal) {
    const nextSession = await login({
      email: formData.get('email'),
      password: formData.get('password'),
    }, signal);
    if (!signal.aborted) finishAuth(nextSession, formData.has('remember'));
  }

  async function handleRegister(formData, signal) {
    const nextSession = await register({
      email: formData.get('email'),
      password: formData.get('password'),
      username: formData.get('username'),
      first_name: formData.get('firstName'),
      last_name: formData.get('lastName'),
    }, signal);
    if (!signal.aborted) finishAuth(nextSession);
  }

  function handleLogout() {
    clearAuthSession();
    setSession(null);
    setDemo(false);
    setSessionError('');
    navigate('login');
  }

  const authPageProps = {
    callbackPending,
    callbackError: ((oauthCallback?.mode === page || oauthCallback?.mode === 'link') && callbackError) || sessionError,
  };
  if (page === 'register') return <RegisterPage onSubmit={handleRegister} {...authPageProps} />;
  if (page === 'login') {
    return <LoginPage onSubmit={handleLogin} onDemo={session ? undefined : () => {
      setDemo(true);
      navigate('home');
    }} {...authPageProps} />;
  }

  return (
    <WorkspaceApp
      key={session?.user.id ?? 'demo'}
      route={route}
      user={session?.user}
      demo={demo}
      navigate={navigate}
      onLogout={handleLogout}
      oauthFeedback={oauthCallback?.mode === 'link' && route.name === 'home' ? {
        error: callbackError, pending: callbackPending, linked,
      } : null}
    />
  );
}
