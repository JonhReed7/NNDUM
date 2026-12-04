import { useEffect, useState } from 'react';
import { PageHeading, Surface, WorkspaceButton } from '../components/WorkspaceUI.jsx';
import {
  AnalysisStatus,
  ProjectFields,
  RecordDialog,
  analysisHref,
  formatWorkspaceDate,
} from '../components/WorkspaceRecords.jsx';
import {
  createProjectSprint,
  deleteProject,
  getProject,
  listAnalyses,
  listProjectSprints,
  updateProject,
} from '../services/api.js';

const historyPageSize = 10;

function ProjectAnalyses({ projectId, sprints }) {
  const [offset, setOffset] = useState(0);
  const [revision, setRevision] = useState(0);
  const [page, setPage] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    const request = new AbortController();
    listAnalyses({ project_id: projectId, limit: historyPageSize + 1, offset }, request.signal)
      .then((items) => { if (!request.signal.aborted) setPage(items); })
      .catch((requestError) => { if (!request.signal.aborted) setError(requestError.message); });
    return () => request.abort();
  }, [projectId, offset, revision]);

  function showPage(nextOffset) {
    setPage(null);
    setError('');
    if (nextOffset === offset) setRevision((value) => value + 1);
    else setOffset(nextOffset);
  }

  return (
    <Surface className="record-surface">
      <div className="section-heading">
        <h2>История анализов</h2>
        <WorkspaceButton secondary onClick={() => showPage(offset)}>Обновить</WorkspaceButton>
      </div>
      {error && <p className="workspace-error" role="alert">{error}</p>}
      {!page && !error && <p className="section-description" role="status">Загружаем историю…</p>}
      {page?.length > 0 && (
        <div className="table-scroll">
          <table className="record-table">
            <thead><tr><th scope="col">Запущен</th><th scope="col">Спринт</th><th scope="col">Статус</th><th scope="col">Действие</th></tr></thead>
            <tbody>
              {page.slice(0, historyPageSize).map((item) => (
                <tr key={item.id}>
                  <td>{formatWorkspaceDate(item.created_at)}</td>
                  <td>{sprints.find((sprint) => sprint.id === item.sprint_id)?.name || '—'}</td>
                  <td><AnalysisStatus status={item.status} /></td>
                  <td><a href={`#/dashboard?analysis=${encodeURIComponent(item.id)}`} className="text-link">Открыть</a></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {page?.length === 0 && <p className="empty-state">На этой странице пока нет анализов.</p>}
      {(offset > 0 || page?.length > historyPageSize) && (
        <div className="record-actions history-pagination" aria-label="Страницы истории">
          {offset > 0 && <WorkspaceButton secondary onClick={() => showPage(offset - historyPageSize)}>Назад</WorkspaceButton>}
          {page?.length > historyPageSize && <WorkspaceButton secondary onClick={() => showPage(offset + historyPageSize)}>Далее</WorkspaceButton>}
        </div>
      )}
    </Surface>
  );
}

export function ProjectPage({ projectId, userId, teams = [], onProjectsChange }) {
  const [project, setProject] = useState(null);
  const [sprints, setSprints] = useState([]);
  const [error, setError] = useState('');
  const [dialog, setDialog] = useState(null);
  const team = teams.find((item) => item.id === project?.team_id);
  const isOwner = Boolean(userId && team?.owner_id === userId);

  useEffect(() => {
    const request = new AbortController();
    Promise.all([getProject(projectId, request.signal), listProjectSprints(projectId, request.signal)])
      .then(([loadedProject, loadedSprints]) => {
        if (request.signal.aborted) return;
        setProject(loadedProject);
        setSprints(loadedSprints);
      })
      .catch((requestError) => { if (!request.signal.aborted) setError(requestError.message); });
    return () => request.abort();
  }, [projectId]);

  async function createSprint(values) {
    const start = new Date(values.start_date);
    const end = new Date(values.end_date);
    if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime()) || end <= start) {
      throw new Error('Время окончания спринта должно быть позже времени начала.');
    }
    const sprint = await createProjectSprint(projectId, {
      name: values.name,
      start_date: start.toISOString(),
      end_date: end.toISOString(),
    });
    setSprints((previous) => [...previous, sprint].sort((a, b) => new Date(b.start_date) - new Date(a.start_date)));
  }

  function closeDialog() {
    setDialog(null);
  }

  return (
    <>
      <PageHeading
        title={project?.name || 'Проект'}
        description={team?.name || ''}
        projectName={project?.name || 'Проект'}
        action={project && <WorkspaceButton href={analysisHref(projectId)}>Новый анализ</WorkspaceButton>}
      />
      {error && <p className="workspace-error" role="alert">{error}</p>}
      {!project && !error && <p className="section-description" role="status">Загружаем проект…</p>}
      {project && (
        <div className="record-stack">
          <Surface className="record-surface">
            <div className="section-heading">
              <h2>Репозиторий проекта</h2>
              {isOwner && (
                <div className="record-actions">
                  <WorkspaceButton secondary onClick={() => setDialog('edit')}>Изменить</WorkspaceButton>
                  <button type="button" className="text-link record-remove" onClick={() => setDialog('delete')}>Удалить проект</button>
                </div>
              )}
            </div>
            <dl className="record-details">
              <div><dt>Репозиторий</dt><dd><a href={project.repo_url} target="_blank" rel="noreferrer">{project.repo_url}</a></dd></div>
              <div><dt>Ветка проекта</dt><dd>{project.branch}</dd></div>
              <div><dt>Часовой пояс</dt><dd>{project.timezone}</dd></div>
              <div><dt>Создан</dt><dd>{formatWorkspaceDate(project.created_at, { time: false, timeZone: project.timezone })}</dd></div>
            </dl>
          </Surface>
          <Surface className="record-surface">
            <div className="section-heading">
              <h2>Спринты</h2>
              {isOwner && <WorkspaceButton secondary onClick={() => setDialog('sprint')}>Добавить спринт</WorkspaceButton>}
            </div>
            {sprints.length ? (
              <div className="table-scroll">
                <table className="record-table">
                  <thead><tr><th scope="col">Спринт</th><th scope="col">Период · {project.timezone}</th><th scope="col">Статус</th><th scope="col">Действие</th></tr></thead>
                  <tbody>
                    {sprints.map((sprint) => {
                      const options = { timeZone: project.timezone };
                      const complete = new Date(sprint.end_date).getTime() <= Date.now();
                      const upcoming = new Date(sprint.start_date).getTime() > Date.now();
                      return (
                        <tr key={sprint.id}>
                          <td>{sprint.name}</td>
                          <td>{formatWorkspaceDate(sprint.start_date, options)} — {formatWorkspaceDate(sprint.end_date, options)}</td>
                          <td>{complete ? 'Завершён' : upcoming ? 'Запланирован' : 'Активен'}</td>
                          <td><a className="text-link" href={analysisHref(projectId, sprint.id)}>Анализ спринта</a></td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            ) : <p className="empty-state">Для проекта пока нет спринтов.</p>}
          </Surface>
          <ProjectAnalyses projectId={projectId} sprints={sprints} />
        </div>
      )}
      {dialog === 'edit' && (
        <RecordDialog
          title="Изменить проект"
          onClose={closeDialog}
          onSave={async (values) => {
            setProject(await updateProject(projectId, values));
            onProjectsChange?.();
          }}
        >
          <ProjectFields project={project} />
        </RecordDialog>
      )}
      {dialog === 'delete' && (
        <RecordDialog
          title="Удалить проект?"
          onClose={closeDialog}
          onSave={async () => {
            await deleteProject(projectId);
            onProjectsChange?.();
            window.location.hash = '#/home?section=projects';
          }}
          destructive
          submitLabel="Удалить проект"
        >
          <p className="dialog-note">Удалятся проект «{project.name}», его спринты и сохранённые результаты анализов.</p>
        </RecordDialog>
      )}
      {dialog === 'sprint' && (
        <RecordDialog title="Добавить спринт" onClose={closeDialog} onSave={createSprint} submitLabel="Добавить спринт">
          <label className="workspace-field">Название спринта<input name="name" required maxLength={120} /></label>
          <label className="workspace-field">Начало<input name="start_date" type="datetime-local" required /></label>
          <label className="workspace-field">Окончание<input name="end_date" type="datetime-local" required /></label>
          <p className="dialog-note">Укажите время по часам устройства ({Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'}).</p>
        </RecordDialog>
      )}
    </>
  );
}
