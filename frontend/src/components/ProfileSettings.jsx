import { useEffect, useRef, useState } from 'react';
import { Modal, WorkspaceButton } from './WorkspaceUI.jsx';
import { startOAuth } from '../services/oauth.js';

export function ProfileSettings({ profile, demo, userName, onSave, onClose }) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const request = useRef(null);

  useEffect(() => () => request.current?.abort(), []);

  async function connect(provider) {
    if (request.current) return;
    const controller = new AbortController();
    request.current = controller;
    setPending(true);
    setError('');
    try {
      await startOAuth(provider, 'link', false, controller.signal);
    } catch (failure) {
      if (!controller.signal.aborted) setError(failure.message);
    } finally {
      if (!controller.signal.aborted) setPending(false);
      request.current = null;
    }
  }

  async function submit(event) {
    event.preventDefault();
    if (request.current) return;
    const firstName = new FormData(event.currentTarget).get('firstName').trim();
    if (!firstName) {
      setError('Введите имя.');
      return;
    }
    const controller = new AbortController();
    request.current = controller;
    setPending(true);
    setError('');
    try {
      await onSave(firstName, controller.signal);
      if (!controller.signal.aborted) onClose();
    } catch (error) {
      if (!controller.signal.aborted) setError(error.message);
    } finally {
      if (!controller.signal.aborted) setPending(false);
      request.current = null;
    }
  }

  return (
    <Modal title="Настройки профиля" onClose={onClose}>
      <form className="profile-settings" onSubmit={submit}>
        <label className="workspace-field">
          Имя
          <input name="firstName" defaultValue={demo ? userName : profile?.first_name ?? ''} maxLength={100} required />
        </label>
        {!demo && (
          <>
            <div className="profile-details">
              {profile?.last_name && <p>Фамилия <strong>{profile.last_name}</strong></p>}
              {profile?.username && <p>Имя пользователя <strong>{profile.username}</strong></p>}
              {profile?.email && <p>Email <strong>{profile.email}</strong></p>}
            </div>
            <label className="workspace-field">
              ID аккаунта
              <input readOnly value={profile?.id ?? ''} onFocus={(event) => event.currentTarget.select()} />
            </label>
            <p className="dialog-note">Передайте этот ID владельцу команды, чтобы он добавил вас.</p>
            <div className="profile-details">
              <WorkspaceButton type="button" disabled={pending} onClick={() => connect('github')}>
                {profile?.has_github_connected ? 'Переподключить GitHub' : 'Подключить GitHub'}
              </WorkspaceButton>
              <WorkspaceButton type="button" disabled={pending} onClick={() => connect('google')}>
                {profile?.has_google_connected ? 'Переподключить Google' : 'Подключить Google'}
              </WorkspaceButton>
            </div>
          </>
        )}
        {error && <p className="workspace-error" role="alert">{error}</p>}
        <WorkspaceButton type="submit" disabled={pending}>{pending ? 'Сохранение…' : 'Сохранить'}</WorkspaceButton>
      </form>
    </Modal>
  );
}
