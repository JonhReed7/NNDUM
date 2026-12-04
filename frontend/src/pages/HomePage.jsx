import { useEffect, useRef, useState } from 'react';
import { ChevronRight, Plus } from 'lucide-react';
import { DesignIcon, Surface, WorkspaceButton } from '../components/WorkspaceUI.jsx';
import { AnalysisStatus, ProjectFields, RecordDialog, formatWorkspaceDate } from '../components/WorkspaceRecords.jsx';
import { initialTeams, projects as demoProjects } from '../data/demo.js';

const teamTones = ['blue', 'cyan', 'violet'];

export function HomePage({
  teams = [],
  projects = [],
  analyses = [],
  userId,
  userName,
  search = '',
  loading,
  error,
  demo,
  onCreateTeam,
  onCreateProject,
  onConnect,
  onOpenProject,
}) {
  const params = new URLSearchParams(search);
  const teamFilter = params.get('team') || '';
  const section = params.get('section');
  const [query, setQuery] = useState('');
  const [teamOffset, setTeamOffset] = useState(0);
  const [creating, setCreating] = useState(null);
  const teamsSection = useRef(null);
  const projectsSection = useRef(null);
  const teamList = demo && !teams.length ? initialTeams : teams;
  const projectList = demo ? demoProjects : projects;
  const teamIds = new Map(teamList.map((team) => [team.id, team]));
  const ownedTeams = teamList.filter((team) => team.owner_id === userId);
  const analysisTeams = demo ? teamList : ownedTeams;
  const analysisTeam = analysisTeams.some((team) => team.id === teamFilter) ? teamFilter : '';
  const projectCounts = new Map();
  const latestAnalyses = new Map();
  for (const project of projectList) {
    projectCounts.set(project.team_id, (projectCounts.get(project.team_id) || 0) + 1);
  }
  for (const item of analyses) {
    const previous = latestAnalyses.get(item.project_id);
    if (item.project_id && (!previous || new Date(item.created_at) > new Date(previous.created_at))) {
      latestAnalyses.set(item.project_id, item);
    }
  }
  const visibleTeamIds = [...teamList.slice(teamOffset), ...teamList.slice(0, teamOffset)].slice(0, 3);
  const visibleProjects = projectList.filter((project) => {
    const repository = project.repo_url || project.repository;
    return (!teamFilter || (project.team_id || project.teamId) === teamFilter) &&
      `${project.name} ${repository}`.toLowerCase().includes(query.trim().toLowerCase());
  });

  useEffect(() => {
    if (!section) return;
    const target = section === 'teams' ? teamsSection : projectsSection;
    target.current?.scrollIntoView({ block: 'start' });
  }, [section, teamFilter]);

  const now = new Date();
  const today = now.toLocaleDateString('ru-RU', { dateStyle: 'long' });

  return (
    <>
      <header className="home-heading">
        <div>
          <h1 id="page-title">Добро пожаловать, {userName}!</h1>
          <p>Ваши команды, проекты и результаты анализа.</p>
        </div>
        <time dateTime={now.toISOString()}>{today}</time>
      </header>
      {error && <p className="workspace-error" role="alert">{error}</p>}
      {loading && <p className="section-description" role="status">Загружаем рабочее пространство…</p>}
      <Surface className="connect-panel">
        <h2>Анализ репозитория</h2>
        <p className="section-description">Укажите ссылку на репозиторий. Готовый анализ можно сохранить как проект.</p>
        <form
          className={`connect-form ${analysisTeams.length ? '' : 'connect-form--standalone'}`}
          onSubmit={(event) => {
            event.preventDefault();
            const data = new FormData(event.currentTarget);
            onConnect(data.get('repository').trim(), data.get('teamId') || '');
          }}
        >
          <label className="connect-input">
            <span className="sr-only">URL репозитория</span>
            <DesignIcon name="home-svg" />
            <input name="repository" type="url" pattern="https?://.+" placeholder="https://github.com/user/repo" required />
          </label>
          {analysisTeams.length > 0 && (
            <label className="connect-team">
              <span className="sr-only">Команда для сохранения проекта</span>
              <select name="teamId" key={analysisTeam} defaultValue={analysisTeam}>
                <option value="">Команда для сохранения</option>
                {analysisTeams.map((team) => <option key={team.id} value={team.id}>{team.name}</option>)}
              </select>
            </label>
          )}
          <WorkspaceButton type="submit">Настроить анализ</WorkspaceButton>
        </form>
      </Surface>
      <section ref={teamsSection} className="home-section" aria-labelledby="teams-title">
        <div className="section-heading">
          <div>
            <h2 id="teams-title">Мои команды</h2>
            <p className="section-description">Команды, в которых вы состоите</p>
          </div>
          {(!demo || onCreateTeam) && (
            <WorkspaceButton secondary onClick={() => setCreating('team')}>
              <DesignIcon name="home-svg1" />
              Создать команду
            </WorkspaceButton>
          )}
        </div>
        {teamList.length > 0 && (
          <div className="team-carousel">
            {teamList.length > 3 && (
              <button
                type="button"
                className="circle-button carousel-previous"
                aria-label="Предыдущие команды"
                onClick={() => setTeamOffset((teamOffset + teamList.length - 1) % teamList.length)}
              ><DesignIcon name="home-svg2" /></button>
            )}
            <div className="team-cards">
              {visibleTeamIds.map((team) => {
                const tone = team.tone || teamTones[teamList.indexOf(team) % teamTones.length];
                const role = demo ? team.role : team.owner_id === userId ? 'Владелец' : 'Участник';
                const href = demo
                  ? `#/home?section=projects&team=${encodeURIComponent(team.id)}`
                  : `#/team?team=${encodeURIComponent(team.id)}`;
                return (
                  <Surface as="article" className={`team-card team-card--${tone}`} key={team.id}>
                    <div className="team-card-top">
                      <span className="team-card-icon">
                        <DesignIcon name={tone === 'cyan' ? 'home-svg5' : tone === 'violet' ? 'home-svg6' : 'home-svg3'} />
                      </span>
                      <span className="team-role">{role}</span>
                    </div>
                    <h3><a href={href}>{team.name}</a></h3>
                    <p>{demo ? team.projects : `Проекты · ${projectCounts.get(team.id) || 0}`}</p>
                    <div className="team-card-bottom">
                      <a className="circle-button" href={href} aria-label={`Открыть команду ${team.name}`}><ChevronRight size={16} aria-hidden="true" /></a>
                    </div>
                  </Surface>
                );
              })}
            </div>
            {teamList.length > 3 && (
              <button
                type="button"
                className="circle-button"
                aria-label="Следующие команды"
                onClick={() => setTeamOffset((teamOffset + 1) % teamList.length)}
              ><DesignIcon name="home-svg2" /></button>
            )}
          </div>
        )}
        {!loading && !error && !teamList.length && <Surface><p className="empty-state">У вас пока нет команд.</p></Surface>}
      </section>
      <section ref={projectsSection} className="home-section projects-section" aria-labelledby="projects-title">
        <div className="section-heading">
          <div>
            <h2 id="projects-title">Мои проекты</h2>
            <p className="section-description">Репозитории, сохранённые в командах</p>
          </div>
          {!demo && ownedTeams.length > 0 && (
            <WorkspaceButton secondary onClick={() => setCreating('project')}><Plus size={16} aria-hidden="true" />Создать проект</WorkspaceButton>
          )}
        </div>
        <div className="project-search-row">
          <label className="project-search">
            <DesignIcon name="home-svg8" />
            <span className="sr-only">Найти проект</span>
            <input type="search" placeholder="Найти проект" value={query} onChange={(event) => setQuery(event.target.value)} />
          </label>
          {teamFilter && <a className="clear-filter" href="#/home?section=projects">{teamIds.get(teamFilter)?.name || 'Команда'} · Сбросить</a>}
        </div>
        <div className="table-scroll project-table-wrapper">
          <table className="project-table">
            <thead>
              <tr><th scope="col">Проект</th><th scope="col">Команда</th><th scope="col">Последний анализ</th><th scope="col">Статус</th><th scope="col"><span className="sr-only">Действие</span></th></tr>
            </thead>
            <tbody>
              {visibleProjects.map((project) => {
                const latest = latestAnalyses.get(project.id);
                const projectTeam = teamIds.get(project.team_id || project.teamId);
                return (
                  <tr key={project.id}>
                    <td>
                      <div className="project-name">
                        <span className="project-icon"><DesignIcon name="home-svg9" /></span>
                        <div><strong>{project.name}</strong><small>{project.repo_url || project.repository}</small></div>
                      </div>
                    </td>
                    <td>{projectTeam?.name || '—'}</td>
                    <td>
                      {demo ? project.lastAnalysis : latest ? (
                        <a className="text-link" href={`#/dashboard?analysis=${encodeURIComponent(latest.id)}`}>{formatWorkspaceDate(latest.created_at)}</a>
                      ) : '—'}
                    </td>
                    <td>{demo ? <AnalysisStatus status={project.status === 'ready' ? 'completed' : 'in_progress'} /> : latest ? <AnalysisStatus status={latest.status} /> : '—'}</td>
                    <td>
                      {demo ? (
                        <button type="button" className="text-link" onClick={() => onOpenProject(project)}>Открыть</button>
                      ) : (
                        <a className="text-link" href={`#/project?project=${encodeURIComponent(project.id)}`}>Открыть</a>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {!loading && !error && !visibleProjects.length && (
            <p className="empty-state">{query || teamFilter ? 'По этому запросу проекты не найдены.' : 'У вас пока нет сохранённых проектов.'}</p>
          )}
        </div>
      </section>
      {creating === 'team' && (
        <RecordDialog
          title="Создать команду"
          onClose={() => setCreating(null)}
          onSave={({ name }) => onCreateTeam(name)}
          submitLabel="Создать команду"
        >
          <label className="workspace-field">Название команды<input name="name" placeholder="Например, Команда Альфа" required maxLength={120} /></label>
        </RecordDialog>
      )}
      {creating === 'project' && (
        <RecordDialog
          title="Создать проект"
          onClose={() => setCreating(null)}
          onSave={onCreateProject}
          submitLabel="Создать проект"
        >
          <label className="workspace-field">
            Команда
            <select name="team_id" required defaultValue={ownedTeams.some((team) => team.id === teamFilter) ? teamFilter : ownedTeams[0]?.id}>
              {ownedTeams.map((team) => <option key={team.id} value={team.id}>{team.name}</option>)}
            </select>
          </label>
          <ProjectFields />
        </RecordDialog>
      )}
    </>
  );
}
