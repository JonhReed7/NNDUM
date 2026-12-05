import { useEffect, useRef, useState } from 'react';
import { PageHeading, Surface, WorkspaceButton } from '../components/WorkspaceUI.jsx';
import { artwork } from '../assets/figma.js';
import { listProjectSprints, startAnalysis } from '../services/api.js';
import { formatAnalysisPeriod } from '../services/report.js';
import './AnalysisReport.css';

const stages = [
  'Загрузка репозитория',
  'Сбор коммитов и данных GitHub',
  'Расчёт метрик',
  'Формирование отчёта',
];

const fieldArtwork = artwork('analysis-vector11');

function AnalysisFrame({ title, projectName, description, busy = false, demo = false, children }) {
  return (
    <>
      <PageHeading title={title} description={description} projectName={projectName} />
      <div className="analysis-grid">
        <Surface art="analysis-vector9" className="analysis-parameters">
          <h2>Параметры репозитория</h2>
          {children}
        </Surface>
        <Surface art="analysis-vector10" className="analysis-stages">
          <h2>Этапы анализа</h2>
          <p className="section-description">Автоматический сбор и расчёт</p>
          <ol>
            {stages.map((stage, index) => (
              <li key={stage}>
                <span style={artwork('analysis-vector15')} aria-hidden="true">
                  {index + 1}
                </span>
                {stage}
              </li>
            ))}
          </ol>
          <p className="section-description" role="status">
            {busy
              ? 'Отправляем задачу в очередь…'
              : demo ? 'На дашборде откроется пример результатов.' : 'Статус задачи и результаты появятся на дашборде.'}
          </p>
        </Surface>
      </div>
    </>
  );
}

function DemoAnalysis({ analysis, teams, onStart }) {
  const [error, setError] = useState('');

  function submit(event) {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.currentTarget));
    if (data.startDate > data.endDate) {
      setError('Конец периода не может быть раньше начала.');
      return;
    }
    onStart({ ...analysis, ...data });
  }

  return (
    <AnalysisFrame
      title="Новый анализ"
      description="Посмотрите, как устроен анализ репозитория"
      projectName={analysis.projectName}
      demo
    >
      <p className="section-description">Демонстрационные данные</p>
      <form onSubmit={submit} onChange={() => setError('')}>
        <fieldset className="analysis-fields">
          <label className="workspace-field">
            Команда
            <select name="teamId" defaultValue={analysis.teamId} style={fieldArtwork} required>
              {teams.map((team) => <option key={team.id} value={team.id}>{team.name}</option>)}
            </select>
          </label>
          <label className="workspace-field">
            URL репозитория
            <input name="repository" type="url" defaultValue={analysis.repository} style={fieldArtwork} required />
          </label>
          <div className="analysis-field-row">
            <label className="workspace-field">
              Ветка
              <input name="branch" defaultValue={analysis.branch} style={fieldArtwork} required />
            </label>
            <label className="workspace-field">
              Хэш коммита · необязательно
              <input name="commit" defaultValue={analysis.commit} style={fieldArtwork} pattern="[a-fA-F0-9]{7,40}" />
            </label>
          </div>
          <div className="analysis-field-row">
            <label className="workspace-field">
              Начало периода
              <input name="startDate" type="date" defaultValue={analysis.startDate} style={fieldArtwork} required />
            </label>
            <label className="workspace-field">
              Конец периода
              <input
                name="endDate"
                type="date"
                defaultValue={analysis.endDate}
                style={fieldArtwork}
                required
                aria-invalid={Boolean(error)}
                aria-describedby={error ? 'period-error' : undefined}
              />
            </label>
          </div>
        </fieldset>
        {error && <p id="period-error" className="workspace-error" role="alert">{error}</p>}
        <WorkspaceButton type="submit" art="analysis-vector14" className="start-analysis">
          Открыть пример
        </WorkspaceButton>
      </form>
    </AnalysisFrame>
  );
}

function LiveAnalysis({ analysis, projects, onStart }) {
  const [projectId, setProjectId] = useState(analysis.projectId || '');
  const [sprintId, setSprintId] = useState(analysis.sprintId || '');
  const [repository, setRepository] = useState(analysis.repository || '');
  const [timezone, setTimezone] = useState(analysis.projectId ? '' : (analysis.timezone || ''));
  const [sprintResponse, setSprintResponse] = useState(null);
  const [sprintAttempt, setSprintAttempt] = useState(0);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const request = useRef(null);

  const project = projects.find((item) => item.id === projectId);
  const sprintState = sprintResponse?.projectId === projectId ? sprintResponse : null;
  const sprints = sprintState?.sprints || [];
  const selectedSprint = sprints.find((sprint) => sprint.id === sprintId);
  const repositoryUrl = projectId ? (project?.repo_url || '') : repository;
  const defaultTimezone = project?.timezone || 'UTC';

  useEffect(() => {
    if (!projectId) return;
    const controller = new AbortController();
    listProjectSprints(projectId, controller.signal).then(
      (items) => {
        if (!controller.signal.aborted) setSprintResponse({ projectId, sprints: items });
      },
      (failure) => {
        if (!controller.signal.aborted) setSprintResponse({ projectId, error: failure.message });
      },
    );
    return () => controller.abort();
  }, [projectId, sprintAttempt]);

  useEffect(() => () => request.current?.abort(), []);

  function changeProject(event) {
    setProjectId(event.target.value);
    setSprintId('');
    setSprintResponse(null);
    setTimezone('');
  }

  async function submit(event) {
    event.preventDefault();
    if (request.current) return;
    if (sprintId && !selectedSprint) {
      setError('Выберите спринт из списка.');
      return;
    }

    const controller = new AbortController();
    request.current = controller;
    setError('');
    setBusy(true);
    try {
      const result = await startAnalysis({
        ...(!projectId && { repo_url: repositoryUrl.trim() }),
        ...(projectId && { project_id: projectId }),
        ...(sprintId && { sprint_id: sprintId }),
        ...(timezone.trim() && { timezone: timezone.trim() }),
      }, controller.signal);
      if (controller.signal.aborted) return;
      const name = new URL(result.repo_url).pathname.split('/').filter(Boolean).at(-1)?.replace(/\.git$/, '');
      onStart({
        ...analysis,
        projectId: result.project_id,
        projectName: project?.name || name || 'Анализ репозитория',
        sprintId: result.sprint_id,
        sprintName: selectedSprint?.name,
        repository: result.repo_url,
        teamId: project?.team_id || analysis.teamId,
        timezone: result.timezone || defaultTimezone,
        branch: project?.branch,
        commit: undefined,
        startDate: selectedSprint?.start_date,
        endDate: selectedSprint?.end_date,
        result,
      });
    } catch (failure) {
      if (!controller.signal.aborted) setError(failure.message);
    } finally {
      if (!controller.signal.aborted) {
        request.current = null;
        setBusy(false);
      }
    }
  }

  return (
    <AnalysisFrame
      title="Новый анализ"
      description="Укажите репозиторий или выберите существующий проект"
      projectName={project?.name || analysis.projectName || 'Новый анализ'}
      busy={busy}
    >
      <p className="section-description">Для расчёта за конкретный период выберите спринт проекта.</p>
      <form onSubmit={submit} onChange={() => setError('')} aria-busy={busy}>
        <fieldset className="analysis-fields" disabled={busy}>
          {(projects.length > 0 || projectId) && (
            <label className="workspace-field">
              Проект
              <select name="projectId" value={projectId} onChange={changeProject} style={fieldArtwork}>
                <option value="">Разовый анализ</option>
                {projectId && !project && <option value={projectId}>Выбранный проект</option>}
                {projects.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
              </select>
            </label>
          )}
          <label className="workspace-field">
            URL репозитория
            <input
              name="repository"
              type="url"
              pattern="https?://.+"
              placeholder="https://github.com/user/repo"
              value={repositoryUrl}
              onChange={(event) => setRepository(event.target.value)}
              readOnly={Boolean(projectId)}
              style={fieldArtwork}
              required
            />
          </label>
          {project?.branch && (
            <p className="section-description analysis-branch">Ветка проекта · <code>{project.branch}</code></p>
          )}
          {projectId && (
            <div className="analysis-field-help">
              <label className="workspace-field">
                Спринт
                <select
                  name="sprint"
                  value={sprintId}
                  onChange={(event) => setSprintId(event.target.value)}
                  style={fieldArtwork}
                  disabled={!sprintState || Boolean(sprintState.error)}
                >
                  <option value="">Вся история репозитория</option>
                  {sprintId && !selectedSprint && <option value={sprintId}>Выбранный спринт</option>}
                  {sprints.map((sprint) => (
                    <option key={sprint.id} value={sprint.id}>
                      {sprint.name} · {formatAnalysisPeriod({
                        startDate: sprint.start_date,
                        endDate: sprint.end_date,
                        timezone: defaultTimezone,
                      }, true)}
                    </option>
                  ))}
                </select>
              </label>
              {!sprintState && <p className="section-description" role="status">Загружаем спринты…</p>}
              {sprintState?.error && (
                <div className="analysis-load-error">
                  <p className="workspace-error" role="alert">{sprintState.error}</p>
                  <WorkspaceButton secondary onClick={() => {
                    setSprintResponse(null);
                    setSprintAttempt((count) => count + 1);
                  }}>
                    Повторить загрузку
                  </WorkspaceButton>
                </div>
              )}
              {sprintState?.sprints?.length === 0 && (
                <p className="section-description">
                  Спринты можно добавить <a href={'#/project?id=' + encodeURIComponent(projectId)}>в проекте</a>.
                </p>
              )}
            </div>
          )}
          <label className="workspace-field">
            Часовой пояс · необязательно
            <input
              name="timezone"
              value={timezone}
              onChange={(event) => setTimezone(event.target.value)}
              list="analysis-timezones"
              placeholder={defaultTimezone}
              maxLength={80}
              style={fieldArtwork}
            />
            <datalist id="analysis-timezones">
              <option value="UTC" />
              <option value="Europe/Moscow" />
              <option value="Asia/Yekaterinburg" />
            </datalist>
          </label>
        </fieldset>
        {error && <p className="workspace-error" role="alert">{error}</p>}
        <WorkspaceButton
          type="submit"
          art="analysis-vector14"
          className="start-analysis"
          disabled={busy || Boolean(projectId && !project) || Boolean(projectId && !sprintState)}
        >
          {busy ? 'Запускаем анализ…' : 'Запустить анализ'}
        </WorkspaceButton>
      </form>
    </AnalysisFrame>
  );
}

export function AnalysisPage({ analysis, teams = [], projects = [], onStart, demo = false }) {
  return demo
    ? <DemoAnalysis analysis={analysis} teams={teams} onStart={onStart} />
    : <LiveAnalysis analysis={analysis} projects={projects} onStart={onStart} />;
}
