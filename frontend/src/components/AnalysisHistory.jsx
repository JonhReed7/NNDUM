import { PageHeading, Surface, WorkspaceButton } from './WorkspaceUI.jsx';
import { AnalysisStatus, analysisStatusLabel, formatWorkspaceDate } from './WorkspaceRecords.jsx';

export function AnalysisHistory({ analyses, projects, page, hasNext, loading, error, onRefresh }) {
  return (
    <>
      <PageHeading
        title="История анализов"
        description="Результаты ваших анализов и анализов проектов, к которым у вас есть доступ"
        action={<WorkspaceButton href="#/analysis">Новый анализ</WorkspaceButton>}
      />
      <Surface className="history-panel">
        {error && <p className="workspace-error" role="alert">{error}</p>}
        {error && <WorkspaceButton secondary onClick={onRefresh}>Обновить</WorkspaceButton>}
        {loading && <p className="section-description" role="status">Загрузка анализов…</p>}
        {!loading && !error && !analyses.length && <p className="empty-state">Анализов пока нет.</p>}
        {analyses.length > 0 && (
          <div className="table-scroll">
            <table className="project-table history-table">
              <thead>
                <tr>
                  <th scope="col">Проект или репозиторий</th>
                  <th scope="col">Создан</th>
                  <th scope="col">Статус</th>
                  <th scope="col"><span className="sr-only">Действие</span></th>
                </tr>
              </thead>
              <tbody>
                {analyses.map((item) => (
                  <tr key={item.id}>
                    <td>{projects.find((project) => project.id === item.project_id)?.name ?? item.repo_url}</td>
                    <td><time dateTime={item.created_at}>{formatWorkspaceDate(item.created_at)}</time></td>
                    <td><AnalysisStatus status={item.status} /></td>
                    <td><a className="text-link" href={`#/dashboard?analysis=${encodeURIComponent(item.id)}`}>Открыть</a></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {(page > 1 || hasNext) && (
          <nav className="history-actions" aria-label="Страницы истории">
            {page > 1 && <WorkspaceButton secondary href={`#/dashboard?page=${page - 1}`}>Назад</WorkspaceButton>}
            {hasNext && <WorkspaceButton secondary href={`#/dashboard?page=${page + 1}`}>Далее</WorkspaceButton>}
          </nav>
        )}
      </Surface>
    </>
  );
}

export function AnalysisStatusPage({ result, repository, error, pending, onRetry, onRefresh }) {
  const status = result?.status;
  return (
    <>
      <PageHeading
        title="Анализ репозитория"
        description={repository}
        action={<WorkspaceButton secondary href="#/dashboard">История анализов</WorkspaceButton>}
      />
      <Surface className="history-panel">
        <h2>{status ? analysisStatusLabel(status) : 'Результаты анализа'}</h2>
        {error && <p className="workspace-error" role="alert">{error}</p>}
        {!status && !error && <p className="section-description" role="status">Загрузка анализа…</p>}
        {status === 'pending' && <p className="section-description" role="status">Задача ожидает свободного обработчика.</p>}
        {status === 'in_progress' && <p className="section-description" role="status">Сервер рассчитывает метрики репозитория.</p>}
        {status === 'failed' && (
          <p className="workspace-error" role="alert">{result.error_message || 'Не удалось завершить анализ.'}</p>
        )}
        {status === 'completed' && !result.metrics_result && (
          <p className="workspace-error" role="alert">Сервер завершил анализ без метрик.</p>
        )}
        <div className="history-actions">
          {error && <WorkspaceButton secondary onClick={onRefresh}>Обновить</WorkspaceButton>}
          {status === 'failed' && result.can_retry && (
            <WorkspaceButton disabled={pending} onClick={onRetry}>{pending ? 'Повторный запуск…' : 'Повторить анализ'}</WorkspaceButton>
          )}
        </div>
      </Surface>
    </>
  );
}
