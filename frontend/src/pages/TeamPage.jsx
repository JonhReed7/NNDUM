import { useEffect, useState } from 'react';
import { PageHeading, Surface, WorkspaceButton } from '../components/WorkspaceUI.jsx';
import { formatWorkspaceDate, RecordDialog } from '../components/WorkspaceRecords.jsx';
import {
  addTeamMember,
  deleteTeam,
  getTeam,
  listTeamMembers,
  removeTeamMember,
  updateTeam,
  updateTeamMember,
} from '../services/api.js';

const roleLabels = { owner: 'Владелец', member: 'Участник' };

function MemberFields({ member }) {
  return (
    <>
      {!member && (
        <label className="workspace-field">
          ID аккаунта DevPulse
          <input name="user_id" required aria-describedby="member-id-help" />
          <small id="member-id-help" className="dialog-note">Участник может скопировать ID в настройках профиля.</small>
        </label>
      )}
      <label className="workspace-field">
        Email автора в Git
        <input name="git_email" type="email" required maxLength={320} defaultValue={member?.git_email} />
      </label>
      <label className="workspace-field">
        Роль в команде
        <input name="role" required maxLength={40} defaultValue={member?.role || 'member'} />
      </label>
    </>
  );
}

export function TeamPage({ teamId, userId, onTeamsChange }) {
  const [team, setTeam] = useState(null);
  const [members, setMembers] = useState([]);
  const [error, setError] = useState('');
  const [dialog, setDialog] = useState(null);
  const isOwner = Boolean(userId && team?.owner_id === userId);

  useEffect(() => {
    const request = new AbortController();
    Promise.all([getTeam(teamId, request.signal), listTeamMembers(teamId, request.signal)])
      .then(([loadedTeam, loadedMembers]) => {
        if (request.signal.aborted) return;
        setTeam(loadedTeam);
        setMembers(loadedMembers);
      })
      .catch((requestError) => { if (!request.signal.aborted) setError(requestError.message); });
    return () => request.abort();
  }, [teamId]);

  async function saveMember(values) {
    if (dialog.member) {
      const current = dialog.member;
      const updated = await updateTeamMember(teamId, current.user_id, values);
      setMembers((previous) => previous.map((member) => member.id === current.id ? updated : member));
      return;
    }
    const created = await addTeamMember(teamId, values);
    setMembers((previous) => [...previous, created]);
  }

  function closeDialog() {
    setDialog(null);
  }

  return (
    <>
      <PageHeading
        title={team?.name || 'Команда'}
        description={team ? `Создана ${formatWorkspaceDate(team.created_at, { time: false })}` : ''}
        projectName="Команда"
        action={team && <WorkspaceButton href={`#/home?section=projects&team=${encodeURIComponent(teamId)}`}>Проекты команды</WorkspaceButton>}
      />
      {error && <p className="workspace-error" role="alert">{error}</p>}
      {!team && !error && <p className="section-description" role="status">Загружаем команду…</p>}
      {team && (
        <div className="record-stack">
          <Surface className="record-surface">
            <div className="section-heading">
              <div>
                <h2>Участники команды</h2>
                <p className="section-description">Git-адрес участника связывает его аккаунт с авторством коммитов.</p>
              </div>
              {isOwner && <WorkspaceButton secondary onClick={() => setDialog({ mode: 'member' })}>Добавить участника</WorkspaceButton>}
            </div>
            {members.length ? (
              <div className="table-scroll">
                <table className="record-table">
                  <thead><tr><th scope="col">Email в Git</th><th scope="col">Роль</th><th scope="col">ID аккаунта</th>{isOwner && <th scope="col">Действия</th>}</tr></thead>
                  <tbody>
                    {members.map((member) => (
                      <tr key={member.id}>
                        <td>{member.git_email}</td>
                        <td>{roleLabels[member.role] || member.role}</td>
                        <td>{member.user_id}</td>
                        {isOwner && (
                          <td>
                            <div className="record-actions">
                              <button type="button" className="text-link" onClick={() => setDialog({ mode: 'member', member })}>Изменить</button>
                              <button type="button" className="text-link record-remove" onClick={() => setDialog({ mode: 'removeMember', member })}>Удалить</button>
                            </div>
                          </td>
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <p className="empty-state">У команды пока нет участников с настроенным Git-адресом.</p>}
          </Surface>
          {isOwner && (
            <Surface className="record-surface">
              <div className="section-heading"><h2>Управление командой</h2></div>
              <div className="record-actions">
                <WorkspaceButton secondary onClick={() => setDialog({ mode: 'rename' })}>Переименовать</WorkspaceButton>
                <button type="button" className="text-link record-remove" onClick={() => setDialog({ mode: 'delete' })}>Удалить команду</button>
              </div>
            </Surface>
          )}
        </div>
      )}
      {dialog?.mode === 'rename' && (
        <RecordDialog
          title="Переименовать команду"
          onClose={closeDialog}
          onSave={async (values) => {
            setTeam(await updateTeam(teamId, values));
            onTeamsChange?.();
          }}
        >
          <label className="workspace-field">Название команды<input name="name" required maxLength={120} defaultValue={team.name} /></label>
        </RecordDialog>
      )}
      {dialog?.mode === 'delete' && (
        <RecordDialog
          title="Удалить команду?"
          onClose={closeDialog}
          onSave={async () => {
            await deleteTeam(teamId);
            onTeamsChange?.();
            window.location.hash = '#/home?section=teams';
          }}
          destructive
          submitLabel="Удалить команду"
        >
          <p className="dialog-note">Удалятся команда «{team.name}», её проекты, спринты и сохранённые результаты анализов.</p>
        </RecordDialog>
      )}
      {dialog?.mode === 'member' && (
        <RecordDialog title={dialog.member ? 'Изменить участника' : 'Добавить участника'} onClose={closeDialog} onSave={saveMember}>
          <MemberFields member={dialog.member} />
        </RecordDialog>
      )}
      {dialog?.mode === 'removeMember' && (
        <RecordDialog
          title="Удалить участника?"
          onClose={closeDialog}
          onSave={async () => {
            await removeTeamMember(teamId, dialog.member.user_id);
            setMembers((previous) => previous.filter((member) => member.id !== dialog.member.id));
          }}
          destructive
          submitLabel="Удалить участника"
        >
          <p className="dialog-note">Участник с адресом {dialog.member.git_email} будет удалён из списка команды.</p>
        </RecordDialog>
      )}
    </>
  );
}
