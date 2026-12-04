import { PageHeading, Surface, WorkspaceButton } from '../components/WorkspaceUI.jsx';
import { figmaAsset, artwork } from '../assets/figma.js';
import { contributors, metrics as demoMetrics } from '../data/demo.js';
import { formatAnalysisPeriod, formatMetricNumber, formatMetricPercent, getReportSummary } from '../services/report.js';
import { SaveAnalysisProject } from './ReportPage.jsx';
import './DashboardPage.css';

const dashboardMetricKeys = [
  'team_engagement', 'pr_first_response_time', 'mutual_pr_review', 'stale_branches',
  'sprint_commits_counts', 'commits_quality', 'readme_analyse', 'repository_cleanliness',
];

function DemoActivity() {
  return (
    <div className="activity-chart" role="img" aria-label="Коммиты по неделям спринта. Неделя 1 — 21, неделя 2 — 29, неделя 3 — 38.">
      <div className="activity-gridlines" aria-hidden="true">
        {[0, 1, 2, 3].map((line) => <span key={line} style={artwork('dashboard-vector14')} />)}
      </div>
      <div className="activity-bars" aria-hidden="true">
        {[21, 29, 38].map((value, index) => (
          <div className="activity-column" key={value}>
            <div className="activity-bar">
              <strong>{value}</strong>
              <img src={figmaAsset(`dashboard-vector${15 + index}`)} alt="" />
            </div>
            <span>Нед. {index + 1}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

function WeekdayActivity({ days = [] }) {
  if (!days.some((day) => day.commits_count > 0)) {
    return <p className="section-description">За этот период нет коммитов для отображения.</p>;
  }
  const maximum = Math.max(...days.map((day) => day.commits_count));
  const labels = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс'];
  const description = days.map((day) => `${labels[day.day_index]} — ${day.commits_count}`).join(', ');
  return (
    <div className="weekday-chart" role="img" aria-label={`Коммиты по дням недели. ${description}.`}>
      {days.map((day) => (
        <div className="weekday-column" key={day.day_index} aria-hidden="true">
          <div className="weekday-bar-track">
            <div className="weekday-bar" style={{ height: `${day.commits_count / maximum * 100}%` }}>
              <strong>{day.commits_count}</strong>
            </div>
          </div>
          <span>{labels[day.day_index]}</span>
        </div>
      ))}
    </div>
  );
}

function ContributorTable({ headings, rows }) {
  if (!rows.length) return <p className="section-description">Данные об авторах за этот период отсутствуют.</p>;
  return (
    <div className="table-scroll">
      <table className="dashboard-contributors">
        <thead><tr>{headings.map((label) => <th scope="col" key={label}>{label}</th>)}</tr></thead>
        <tbody>
          {rows.map(([name, ...values], index) => (
            <tr key={`${name}-${index}`}>
              <th scope="row">{name}</th>
              {values.map((value, column) => <td key={headings[column + 1]}>{value}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ContributorPanel({ metrics, demo, reportHref }) {
  const ratings = metrics?.developer_ratings?.developers || [];
  const authors = metrics?.changes_volume_distribution?.authors || [];
  let headings = ['Автор Git', 'Изменено символов', 'Доля'];
  let rows = authors.map(({ author, changed_chars, share_percent }) => [author, formatMetricNumber(changed_chars), formatMetricPercent(share_percent)]);
  if (ratings.length) {
    headings = ['GitHub', 'Рейтинг', 'Покрытие данных'];
    rows = ratings.map((person) => [`@${person.github_login}`, formatMetricNumber(person.rating_100), formatMetricPercent(person.data_coverage_percent)]);
  } else if (demo) {
    headings = ['Участник', 'Коммиты', 'PR', 'Ревью'];
    rows = contributors.map((person) => [person.name, person.commits, person.prs, person.reviews]);
  }
  return (
    <Surface art="dashboard-vector20" className="contributors-panel">
      <h2>{ratings.length ? 'Рейтинг разработчиков' : 'Вклад авторов'}</h2>
      <ContributorTable headings={headings} rows={rows.slice(0, 8)} />
      {rows.length > 8 && <a className="methodology-link" href={reportHref}>Все участники в отчёте</a>}
    </Surface>
  );
}

function AnalysisSignals({ metrics, demo }) {
  const branches = metrics?.stale_branches;
  const responses = metrics?.pr_first_response_time;
  const cleanliness = metrics?.repository_cleanliness;
  const signals = demo ? [
    { title: '2 ветки без активности', note: 'Уточните статус задач на синке.' },
    { title: 'Ревью стало быстрее', note: 'Медиана первого ответа снизилась с 14 до 9 ч.' },
  ] : [
    branches?.stale_branches_count > 0 && {
      title: `Ветки без активности · ${branches.stale_branches_count}`,
      note: `Порог неактивности · ${branches.stale_days_threshold} дн.`,
    },
    responses?.unanswered_prs_count > 0 && {
      title: `PR без ответа · ${responses.unanswered_prs_count}`,
      note: `Всего PR за период · ${responses.total_prs_in_sprint}`,
    },
    cleanliness?.dirty_commits_count > 0 && {
      title: `Коммиты с нарушениями · ${cleanliness.dirty_commits_count}`,
      note: 'Подробности по файлам доступны в отчёте.',
    },
  ].filter(Boolean);
  return (
    <Surface art="dashboard-vector13" className="discussion-panel">
      <h2>Что обсудить</h2>
      {signals.length ? signals.map((signal, index) => (
        <div key={signal.title} className={`signal ${index === 0 ? 'signal--warning' : ''}`} style={artwork(index === 0 ? 'dashboard-vector18' : 'dashboard-vector19')}>
          <strong>{signal.title}</strong>
          <p>{signal.note}</p>
        </div>
      )) : <p className="section-description">Доступные метрики не отметили ветки без активности, PR без ответа или нарушения чистоты.</p>}
    </Surface>
  );
}

export function DashboardPage({ analysis, demo, teamName, teams, userId, onPrint, onSaved }) {
  const result = analysis.result;
  const metrics = result?.metrics_result;
  const analysisId = result?.id || analysis.id;
  const reportHref = analysisId ? `#/report?analysis=${encodeURIComponent(analysisId)}` : '#/report';
  const summary = getReportSummary(metrics);
  const cardOptions = dashboardMetricKeys.map((key) => summary.find((metric) => metric.key === key));
  const displayCards = demo ? demoMetrics.slice(0, 4) : cardOptions.filter((metric) => metric?.available).slice(0, 4);
  const branch = demo ? analysis.branch : result?.branch;
  const cleanliness = metrics?.repository_cleanliness;
  return (
    <>
      <PageHeading
        title={teamName ? 'Дашборд команды' : 'Дашборд репозитория'}
        description={[analysis.projectName || analysis.repository, teamName].filter(Boolean).join(' · ')}
        projectName={analysis.projectName || 'Анализ репозитория'}
        action={<WorkspaceButton href="#/methodology" art="dashboard-vector9">Открыть методику</WorkspaceButton>}
      >
        <div className="sprint-toolbar">
          <span className="sprint-period" style={artwork('dashboard-vector10')}>
            {analysis.sprintName && analysis.startDate && analysis.endDate && `${analysis.sprintName} · `}
            {formatAnalysisPeriod(analysis, true)}
          </span>
          {branch && <span className="branch-label">Ветка · {branch}</span>}
        </div>
      </PageHeading>
      <div className="metric-cards">
        {displayCards.map((metric) => (
          <Surface as="article" key={metric.key || metric.name} art="dashboard-vector11" className="metric-card">
            <h2>{metric.name}</h2>
            <strong>{metric.value}</strong>
            {metric.note && <p>{metric.note}</p>}
          </Surface>
        ))}
      </div>
      <div className="dashboard-grid">
        <Surface art="dashboard-vector12" className="activity-panel">
          <h2>Активность коммитов</h2>
          <p className="section-description">{demo ? 'Коммиты по неделям спринта' : 'Коммиты по дням недели без учёта слияний'}</p>
          {demo ? <DemoActivity /> : <WeekdayActivity days={metrics?.regularity_heatmap?.by_weekday} />}
        </Surface>
        <AnalysisSignals metrics={metrics} demo={demo} />
        <ContributorPanel metrics={metrics} demo={demo} reportHref={reportHref} />
        <Surface art="dashboard-vector21" className="dashboard-report-panel">
          <h2><a href={reportHref}>Отчёт</a></h2>
          <a className="section-description report-description" href={reportHref}>Открыть полный отчёт по метрикам</a>
          <dl className="dashboard-report-stats">
            <div style={artwork('dashboard-vector23')}>
              <dt>Покрытие</dt>
              <dd>{demo ? '9 из 9' : `${summary.filter((metric) => metric.available).length} из ${summary.length}`} метрик</dd>
            </div>
            <div style={artwork('dashboard-vector23')}>
              <dt>Коммиты с нарушениями</dt>
              <dd>{demo ? '0' : formatMetricNumber(cleanliness?.dirty_commits_count)}</dd>
            </div>
          </dl>
          <div className="dashboard-report-actions">
            <WorkspaceButton art="dashboard-vector22" onClick={onPrint}>Скачать PDF</WorkspaceButton>
            {!demo && <SaveAnalysisProject analysis={analysis} teams={teams} userId={userId} onSaved={onSaved} />}
          </div>
        </Surface>
      </div>
    </>
  );
}
