import { useState } from 'react';
import { Modal, WorkspaceButton } from './WorkspaceUI.jsx';
import './WorkspaceRecords.css';

const analysisStatuses = {
  pending: ['В очереди', 'processing'],
  in_progress: ['Анализируется', 'processing'],
  completed: ['Готов', 'ready'],
  failed: ['Ошибка', 'failed'],
};

export function analysisStatusLabel(status) {
  return analysisStatuses[status]?.[0] ?? 'Без анализа';
}

export function AnalysisStatus({ status }) {
  const tone = analysisStatuses[status]?.[1] ?? 'empty';
  return <span className={`status-badge status-badge--${tone}`}>{analysisStatusLabel(status)}</span>;
}

export function formatWorkspaceDate(value, { time = true, timeZone } = {}) {
  if (!value) return '—';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '—';
  const options = { dateStyle: 'medium', ...(time && { timeStyle: 'short' }) };
  try {
    return date.toLocaleString('ru-RU', { ...options, timeZone });
  } catch {
    return date.toLocaleString('ru-RU', options);
  }
}

export function analysisHref(projectId, sprintId) {
  const params = new URLSearchParams({ project: projectId });
  if (sprintId) params.set('sprint', sprintId);
  return `#/analysis?${params}`;
}

export function ProjectFields({ project }) {
  const browserTimezone = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';
  return (
    <>
      <label className="workspace-field">
        Название проекта
        <input name="name" required maxLength={160} defaultValue={project?.name} />
      </label>
      <label className="workspace-field">
        URL репозитория
        <input
          name="repo_url"
          type="url"
          pattern="https?://.+"
          placeholder="https://github.com/user/repo"
          required
          defaultValue={project?.repo_url}
        />
      </label>
      <label className="workspace-field">
        Ветка проекта
        <input name="branch" required maxLength={255} defaultValue={project?.branch || 'main'} />
      </label>
      <label className="workspace-field">
        Часовой пояс
        <input
          name="timezone"
          placeholder="Asia/Yekaterinburg"
          required
          maxLength={80}
          defaultValue={project?.timezone || browserTimezone}
        />
      </label>
    </>
  );
}

export function RecordDialog({ title, onClose, onSave, submitLabel = 'Сохранить', destructive, children }) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');

  async function submit(event) {
    event.preventDefault();
    if (pending) return;
    const formData = new FormData(event.currentTarget);
    const values = Object.fromEntries([...formData].map(([key, value]) => [key, value.trim()]));
    if (Object.values(values).some((value) => !value)) {
      setError('Заполните все поля.');
      return;
    }
    setPending(true);
    setError('');
    try {
      await onSave(values);
      onClose();
    } catch (requestError) {
      setError(requestError.message);
      setPending(false);
    }
  }

  return (
    <Modal title={title} onClose={(event) => {
      if (pending) event?.preventDefault();
      else onClose();
    }}>
      <form className="record-form" onSubmit={submit}>
        <fieldset disabled={pending}>{children}</fieldset>
        {error && <p className="workspace-error" role="alert">{error}</p>}
        <div className="record-actions">
          <WorkspaceButton type="submit" className={destructive ? 'record-delete' : ''} disabled={pending}>
            {pending ? 'Подождите…' : submitLabel}
          </WorkspaceButton>
          <WorkspaceButton secondary onClick={onClose} disabled={pending}>Отмена</WorkspaceButton>
        </div>
      </form>
    </Modal>
  );
}
