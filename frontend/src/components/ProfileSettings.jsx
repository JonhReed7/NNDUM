import { useEffect, useRef, useState } from 'react';
import { Modal, WorkspaceButton } from './WorkspaceUI.jsx';

export function ProfileSettings({ profile, demo, userName, onSave, onClose }) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const request = useRef(null);

  useEffect(() => () => request.current?.abort(), []);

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
          </>
        )}
        {error && <p className="workspace-error" role="alert">{error}</p>}
        <WorkspaceButton type="submit" disabled={pending}>{pending ? 'Сохранение…' : 'Сохранить'}</WorkspaceButton>
      </form>
    </Modal>
  );
}
