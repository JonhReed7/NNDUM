import { useEffect, useRef, useState } from 'react';
import { Modal, PageHeading, Surface, WorkspaceButton } from '../components/WorkspaceUI.jsx';
import { artwork } from '../assets/figma.js';
import { formatPeriod, metrics as demoMetrics } from '../data/demo.js';
import { saveAnalysisAsProject } from '../services/api.js';
import {
  downloadReportCsv, formatAnalysisPeriod, getReportDetails, getReportPassport, getReportSummary,
} from '../services/report.js';
import './AnalysisReport.css';

export function SaveAnalysisProject({ analysis, teams = [], userId, onSaved }) {
  const [dialogOpen, setDialogOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [savedProject, setSavedProject] = useState(null);
  const [error, setError] = useState('');
  const request = useRef(null);
  const result = analysis.result;
  const ownedTeams = teams.filter((team) => team.owner_id === userId);

  useEffect(() => () => request.current?.abort(), []);

  if (result?.status !== 'completed' || result.project_id || result.user_id !== userId) return null;
  if (savedProject) {
    return <a href={'#/project?id=' + encodeURIComponent(savedProject.id)}>Открыть сохранённый проект</a>;
  }
  if (!ownedTeams.length) {
    return (
      <p className="section-description">
        Чтобы сохранить анализ как проект, <a href="#/home?section=teams">создайте команду</a>.
      </p>
    );
  }

  async function save(event) {
    event.preventDefault();
    if (request.current) return;
    const form = new FormData(event.currentTarget);
    const name = form.get('name').trim();
    if (!name) {
      setError('Введите название проекта.');
      return;
    }

    const controller = new AbortController();
    request.current = controller;
    setSaving(true);
    setError('');
    try {
      const project = await saveAnalysisAsProject(result.id, { team_id: form.get('teamId'), name }, controller.signal);
      if (controller.signal.aborted) return;
      setSavedProject(project);
      setDialogOpen(false);
      onSaved?.(project);
    } catch (failure) {
      if (!controller.signal.aborted) setError(failure.message);
    } finally {
      if (!controller.signal.aborted) {
        request.current = null;
        setSaving(false);
      }
    }
  }

  return (
    <>
      <WorkspaceButton
        secondary
        onClick={() => {
          setError('');
          setDialogOpen(true);
        }}
      >
        Сохранить как проект
      </WorkspaceButton>
      {dialogOpen && (
        <Modal title="Сохранить анализ как проект" onClose={(event) => {
          if (saving) event?.preventDefault();
          else setDialogOpen(false);
        }}>
          <form onSubmit={save} onChange={() => setError('')} aria-busy={saving}>
            <fieldset className="analysis-fields" disabled={saving}>
              <label className="workspace-field">
                Название проекта
                <input name="name" defaultValue={analysis.projectName} required maxLength={160} />
              </label>
              <label className="workspace-field">
                Команда
                <select
                  name="teamId"
                  defaultValue={ownedTeams.some((team) => team.id === analysis.teamId) ? analysis.teamId : ownedTeams[0].id}
                  required
                >
                  {ownedTeams.map((team) => <option key={team.id} value={team.id}>{team.name}</option>)}
                </select>
              </label>
            </fieldset>
            {error && <p className="workspace-error" role="alert">{error}</p>}
            <div className="report-dialog-actions">
              <WorkspaceButton secondary onClick={() => setDialogOpen(false)} disabled={saving}>
                Отмена
              </WorkspaceButton>
              <WorkspaceButton type="submit" disabled={saving}>{saving ? 'Сохраняем…' : 'Сохранить'}</WorkspaceButton>
            </div>
          </form>
        </Modal>
      )}
    </>
  );
}

function ReportDetails({ details, printable }) {
  if (!details.length) return null;
  return (
    <Surface className="report-details">
      <h2>Детализация метрик</h2>
      {details.map(({ title, headings, rows, heatmap }) => (
        <details key={title} open={printable || undefined}>
          <summary>{title}</summary>
          <div className="table-scroll">
            <table className={'report-detail-table' + (heatmap ? ' report-heatmap' : '')} aria-label={title}>
              <thead>
                <tr>{headings.map((label) => <th key={label} scope="col">{label}</th>)}</tr>
              </thead>
              <tbody>
                {rows.map(([label, ...cells], index) => (
                  <tr key={index}>
                    <th scope="row">{label}</th>
                    {cells.map((value, column) => (
                      <td key={column} data-active={heatmap && value !== '0' && value !== '—' ? 'true' : undefined}>
                        {value}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      ))}
    </Surface>
  );
}

export function ReportPage({ analysis, teamName, teams, userId, onSaved, demo = false, printable = false }) {
  const result = analysis?.result;
  const metrics = result?.metrics_result;
  const search = result?.id ? '?analysis=' + encodeURIComponent(result.id) : '';
  const period = demo ? formatPeriod(analysis) : formatAnalysisPeriod(analysis);
  const description = [teamName, analysis?.sprintName !== period && analysis?.sprintName, period].filter(Boolean).join(' · ');
  const title = demo || analysis?.sprintId ? 'Отчёт за спринт' : 'Отчёт по репозиторию';

  if (!demo && !metrics) {
    if (printable) return null;
    return (
      <>
        <PageHeading title={title} description={description} projectName={analysis?.projectName || 'Отчёты'} />
        <Surface className="report-details">
          <h2>Нет результатов для отчёта</h2>
          <p className="section-description">Проверьте статус запущенного анализа на дашборде.</p>
          <WorkspaceButton secondary href={'#/dashboard' + search}>Открыть дашборд</WorkspaceButton>
        </Surface>
      </>
    );
  }

  const summary = demo ? demoMetrics : getReportSummary(metrics);
  const passport = getReportPassport(analysis, summary, demo);

  return (
    <>
      <PageHeading
        headingId={printable ? 'print-report-title' : 'page-title'}
        title={title}
        description={description}
        projectName={analysis.projectName}
        action={
          !printable && (
            <WorkspaceButton art="report-vector9" onClick={() => downloadReportCsv(analysis, teamName, demo)}>
              Скачать CSV
            </WorkspaceButton>
          )
        }
      />
      <div className={'report-grid' + (demo ? '' : ' report-grid--live')}>
        <Surface art="report-vector10" className="sprint-results">
          <h2>{demo || analysis.sprintId ? 'Итоги спринта' : 'Итоги анализа'}</h2>
          <div className="table-scroll">
            <table className="results-table">
              <thead>
                <tr>
                  <th scope="col">Метрика</th>
                  <th scope="col">Значение</th>
                </tr>
              </thead>
              <tbody>
                {summary.map((metric) => (
                  <tr key={metric.name} style={artwork('report-vector12')}>
                    <th scope="row">{metric.name}</th>
                    <td>
                      {metric.value}
                      {!demo && metric.note && <span className="report-metric-note">{metric.note}</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Surface>
        <Surface art="report-vector11" className="report-passport">
          <h2>Паспорт отчёта</h2>
          <dl>
            {passport.map(([label, value]) => (
              <div key={label} style={artwork('report-vector13')}>
                <dt>{label}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
          {demo && (
            <div className="sprint-signal" style={artwork('report-vector14')}>
              <strong>Сигнал спринта</strong>
              <p>Первый отклик на PR стал быстрее.</p>
              <p>Две ветки требуют уточнения статуса.</p>
            </div>
          )}
          {!printable && (
            <div className="report-passport-actions">
              <a href={'#/methodology' + search} className="methodology-link">
                Открыть методику расчёта
              </a>
              {!demo && (
                <SaveAnalysisProject key={result.id} analysis={analysis} teams={teams} userId={userId} onSaved={onSaved} />
              )}
            </div>
          )}
        </Surface>
      </div>
      {!demo && <ReportDetails details={getReportDetails(metrics)} printable={printable} />}
      {printable && demo && (
        <p className="print-demo-note">
          DevPulse · Демонстрационные данные · {analysis.repository}
        </p>
      )}
    </>
  );
}
