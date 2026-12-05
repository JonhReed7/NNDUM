import { useEffect, useState } from 'react';
import { AnalysisHistory, AnalysisStatusPage } from './components/AnalysisHistory.jsx';
import { WorkspaceLayout } from './components/WorkspaceLayout.jsx';
import { PageHeading, WorkspaceButton } from './components/WorkspaceUI.jsx';
import { defaultAnalysis, initialTeams } from './data/demo.js';
import { useAnalysisResult } from './hooks/useAnalysisResult.js';
import { AnalysisPage } from './pages/AnalysisPage.jsx';
import { DashboardPage } from './pages/DashboardPage.jsx';
import { HomePage } from './pages/HomePage.jsx';
import { MethodologyPage } from './pages/MethodologyPage.jsx';
import { ProjectPage } from './pages/ProjectPage.jsx';
import { ReportPage } from './pages/ReportPage.jsx';
import { TeamPage } from './pages/TeamPage.jsx';
import {
  createProject, createTeam, getProfile, listAnalyses, listProjects, listProjectSprints, listTeams,
  retryAnalysis, updateProfile,
} from './services/api.js';

const HISTORY_PAGE_SIZE = 25;

function detailPath(page, parameter, value) {
  return `${page}?${new URLSearchParams({ [parameter]: value })}`;
}

function repositoryName(url) {
  return url?.replace(/\/+$/, '').split('/').at(-1)?.replace(/\.git$/, '') || '';
}

function projectContext(project) {
  if (!project) return {};
  return {
    projectId: project.id,
    teamId: project.team_id,
    projectName: project.name,
    repository: project.repo_url,
    branch: project.branch,
    timezone: project.timezone,
  };
}

function useWorkspaceData(demo, refresh) {
  const [data, setData] = useState({ teams: [], projects: [], errors: [], loaded: false });
  useEffect(() => {
    if (demo) return;
    const controller = new AbortController();
    async function read() {
      const [teams, projects] = await Promise.allSettled([
        listTeams(controller.signal), listProjects(controller.signal),
      ]);
      if (controller.signal.aborted) return;
      setData((previous) => ({
        teams: teams.status === 'fulfilled' ? teams.value : previous.teams,
        projects: projects.status === 'fulfilled' ? projects.value : previous.projects,
        errors: [teams, projects].filter((value) => value.status === 'rejected').map((value) => value.reason.message),
        loaded: true,
      }));
    }
    read();
    return () => controller.abort();
  }, [demo, refresh]);
  return data;
}

function useHistory(enabled, page, refresh) {
  const [history, setHistory] = useState(null);
  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    listAnalyses({ limit: HISTORY_PAGE_SIZE + 1, offset: (page - 1) * HISTORY_PAGE_SIZE }, controller.signal)
      .then((items) => {
        if (!controller.signal.aborted) setHistory({ page, items });
      })
      .catch((error) => {
        if (!controller.signal.aborted) setHistory({ page, error: error.message });
      });
    return () => controller.abort();
  }, [enabled, page, refresh]);
  return history?.page === page ? history : {};
}

export function WorkspaceApp({ route, user, demo, navigate, onLogout, oauthFeedback }) {
  const [profile, setProfile] = useState(user);
  const [demoTeams, setDemoTeams] = useState(initialTeams);
  const [demoAnalysis, setDemoAnalysis] = useState(defaultAnalysis);
  const [draft, setDraft] = useState({});
  const [submitted, setSubmitted] = useState(null);
  const [refresh, setRefresh] = useState(0);
  const [analysisRefresh, setAnalysisRefresh] = useState(0);
  const [retry, setRetry] = useState(null);
  const [sprint, setSprint] = useState(null);
  const params = new URLSearchParams(route.search);
  const isResultPage = ['dashboard', 'report', 'methodology'].includes(route.name);
  const analysisId = !demo && isResultPage ? params.get('analysis') : null;
  const showHistory = !demo && !analysisId && ['dashboard', 'report'].includes(route.name);
  const requestedPage = Number(params.get('page'));
  const page = showHistory && Number.isSafeInteger(requestedPage) && requestedPage > 1 && requestedPage < 1000000
    ? requestedPage : 1;
  const workspace = useWorkspaceData(demo, refresh);
  const history = useHistory(!demo && (showHistory || route.name === 'home'), page, refresh);
  const { result, error: resultError } = useAnalysisResult(analysisId, analysisRefresh);
  const teams = demo ? demoTeams : workspace.teams;
  const projects = workspace.projects;
  const userName = profile?.first_name || profile?.username || (demo ? 'Максим' : profile?.email) || 'гость';
  const formProjectId = route.name === 'analysis' ? params.get('project') : null;
  const formSprintId = route.name === 'analysis' ? params.get('sprint') : null;
  const projectId = result?.project_id ?? formProjectId;
  const project = projects.find((item) => item.id === projectId);
  const selectedSprint = sprint?.id === result?.sprint_id ? sprint : null;

  useEffect(() => {
    if (demo) return;
    const controller = new AbortController();
    getProfile(controller.signal)
      .then((current) => {
        if (!controller.signal.aborted) setProfile((previous) => ({ ...previous, ...current }));
      })
      .catch(() => {
        // The signed-in profile still supplies the identity while the server is unavailable.
      });
    return () => controller.abort();
  }, [demo, user]);

  useEffect(() => {
    if (!result?.project_id || !result.sprint_id) return;
    const controller = new AbortController();
    listProjectSprints(result.project_id, controller.signal)
      .then((sprints) => {
        if (!controller.signal.aborted) setSprint(sprints.find((item) => item.id === result.sprint_id) ?? null);
      })
      .catch(() => {
        // Analysis data remains available with the sprint ID if sprint details cannot be loaded.
      });
    return () => controller.abort();
  }, [result?.project_id, result?.sprint_id]);

  function refreshWorkspace() {
    setRefresh((version) => version + 1);
  }

  async function addTeam(name) {
    if (demo) {
      setDemoTeams((items) => [...items, {
        id: `team-${Date.now()}`, name, role: 'Владелец', projects: '0 проектов', members: [], tone: 'blue',
      }]);
      return;
    }
    const team = await createTeam({ name });
    refreshWorkspace();
    return team;
  }

  async function addProject(payload) {
    const saved = await createProject(payload);
    refreshWorkspace();
    return saved;
  }

  async function saveName(firstName, signal) {
    const current = demo ? { first_name: firstName } : await updateProfile({ first_name: firstName }, signal);
    if (!signal?.aborted) setProfile((previous) => ({ ...previous, ...current }));
  }

  function connect(repository, teamId) {
    const next = { repository, teamId, projectName: repositoryName(repository) };
    if (demo) setDemoAnalysis({ ...defaultAnalysis, ...next, commit: '' });
    else setDraft(next);
    navigate('analysis');
  }

  function openProject(item) {
    if (demo) {
      setDemoAnalysis({
        ...defaultAnalysis,
        projectName: item.name,
        repository: `https://github.com/${item.repository}`,
        teamId: item.teamId,
      });
      navigate(item.status === 'processing' ? 'analysis' : 'dashboard');
    } else {
      navigate(detailPath('project', 'project', item.id));
    }
  }

  function start(next) {
    if (demo) {
      setDemoAnalysis(next);
      navigate('dashboard');
    } else {
      setSubmitted(next);
      setDraft({});
      refreshWorkspace();
      navigate(detailPath('dashboard', 'analysis', next.result.id));
    }
  }

  function refreshAnalysis() {
    setRetry(null);
    setAnalysisRefresh((version) => version + 1);
  }

  async function retryCurrent() {
    const id = analysisId;
    setRetry({ id, pending: true });
    try {
      await retryAnalysis(id);
      refreshWorkspace();
      refreshAnalysis();
    } catch (error) {
      setRetry({ id, error: error.message });
    }
  }

  const form = demo ? demoAnalysis : formProjectId
    ? { ...projectContext(project), projectId: formProjectId, sprintId: formSprintId }
    : draft;
  const analysis = demo ? demoAnalysis : {
    ...(submitted?.result.id === analysisId && submitted),
    ...projectContext(project),
    id: result?.id,
    projectId: result?.project_id,
    repository: result?.repo_url,
    projectName: project?.name || repositoryName(result?.repo_url),
    branch: result?.branch || project?.branch,
    timezone: result?.timezone || result?.metrics_result?.regularity_heatmap?.timezone || project?.timezone,
    sprintId: result?.sprint_id,
    sprintName: selectedSprint?.name,
    startDate: selectedSprint?.start_date,
    endDate: selectedSprint?.end_date,
    result,
  };
  const team = teams.find((item) => item.id === analysis.teamId);
  const resultPageProps = { analysis, demo, teamName: team?.reportName || team?.name, teams, userId: user?.id };
  const hasResult = demo || (result?.status === 'completed' && Boolean(result.metrics_result));
  const teamId = params.get('team') || params.get('id');
  const detailProjectId = params.get('project') || params.get('id');

  let content;
  if (route.name === 'home') {
    content = <HomePage
      teams={teams}
      projects={projects}
      analyses={history.items ?? []}
      userName={userName}
      userId={user?.id}
      demo={demo}
      search={route.search}
      loading={!demo && !workspace.loaded}
      error={[...workspace.errors, history.error].filter(Boolean).join(' ')}
      onConnect={connect}
      onOpenProject={openProject}
      onCreateTeam={addTeam}
      onCreateProject={addProject}
    />;
  } else if (route.name === 'team' && teamId && !demo) {
    content = <TeamPage key={teamId} teamId={teamId} userId={user?.id} onTeamsChange={refreshWorkspace} />;
  } else if (route.name === 'project' && detailProjectId && !demo) {
    content = <ProjectPage key={detailProjectId} projectId={detailProjectId} userId={user?.id} teams={teams} onProjectsChange={refreshWorkspace} />;
  } else if (route.name === 'analysis') {
    content = formProjectId && (!workspace.loaded || !project) ? (
      <PageHeading
        title="Новый анализ"
        description={!workspace.loaded ? 'Загрузка проекта…' : workspace.errors[0] || 'Проект не найден.'}
        action={<WorkspaceButton href="#/analysis">Анализ без проекта</WorkspaceButton>}
      />
    ) : <AnalysisPage key={`${form.projectId ?? ''}:${form.sprintId ?? ''}:${form.repository ?? ''}`} analysis={form} teams={teams} projects={projects} userId={user?.id} demo={demo} onStart={start} />;
  } else if (route.name === 'methodology') {
    content = <MethodologyPage analysis={analysis} demo={demo} />;
  } else if (showHistory) {
    content = <AnalysisHistory
      analyses={history.items?.slice(0, HISTORY_PAGE_SIZE) ?? []}
      projects={projects}
      page={page}
      hasNext={history.items?.length > HISTORY_PAGE_SIZE}
      loading={!history.page}
      error={history.error}
      onRefresh={refreshWorkspace}
    />;
  } else if (isResultPage && !hasResult) {
    content = <AnalysisStatusPage
      result={result}
      repository={result?.repo_url}
      error={resultError || (retry?.id === analysisId ? retry.error : undefined)}
      pending={retry?.id === analysisId && retry.pending}
      onRetry={result && result.user_id === user?.id ? retryCurrent : undefined}
      onRefresh={refreshAnalysis}
    />;
  } else if (route.name === 'dashboard') {
    content = <DashboardPage {...resultPageProps} onPrint={() => window.print()} onSaved={() => { refreshAnalysis(); refreshWorkspace(); }} />;
  } else if (route.name === 'report') {
    content = <ReportPage {...resultPageProps} onSaved={() => { refreshAnalysis(); refreshWorkspace(); }} />;
  } else {
    content = <PageHeading title="Страница недоступна" action={<WorkspaceButton href="#/home">На главную</WorkspaceButton>} />;
  }

  return (
    <>
      <WorkspaceLayout
        route={route.name}
        search={route.search}
        analysisId={analysisId}
        teams={teams}
        profile={profile}
        demo={demo}
        userName={userName}
        onNameChange={saveName}
        onLogout={onLogout}
      >
        {oauthFeedback?.error && <p className="workspace-error" role="alert">{oauthFeedback.error}</p>}
        {oauthFeedback?.pending && <p role="status">Подключаем аккаунт…</p>}
        {oauthFeedback?.linked && <p role="status">Способ входа подключён.</p>}
        {content}
      </WorkspaceLayout>
      {hasResult && ['dashboard', 'report'].includes(route.name) && (
        <div className="print-report"><ReportPage {...resultPageProps} printable /></div>
      )}
    </>
  );
}
