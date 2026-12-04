import { formatPeriod, metrics as demoMetrics } from '../data/demo.js';

const numberFormat = new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 2 });

export function formatMetricNumber(value, unit = '') {
  return typeof value === 'number' && Number.isFinite(value) ? numberFormat.format(value) + unit : '—';
}

export function formatMetricPercent(value) {
  return formatMetricNumber(value, '%');
}

export function formatAnalysisPeriod(analysis, short = false) {
  if (!analysis?.startDate || !analysis?.endDate) {
    return analysis?.sprintName || (analysis?.sprintId ? 'Период спринта' : 'Вся история репозитория');
  }

  const options = { day: 'numeric', month: short ? 'short' : 'long', ...(!short && { year: 'numeric' }) };
  const timeZone = /\dT/.test(analysis.startDate) ? analysis.timezone || 'UTC' : 'UTC';
  try {
    const formatter = new Intl.DateTimeFormat('ru-RU', { ...options, timeZone });
    return formatter.formatRange(new Date(analysis.startDate), new Date(analysis.endDate));
  } catch {
    return analysis.startDate + ' — ' + analysis.endDate;
  }
}

function formatTimestamp(value, timeZone = 'UTC') {
  if (!value) return '—';
  try {
    return new Intl.DateTimeFormat('ru-RU', { dateStyle: 'medium', timeStyle: 'short', timeZone })
      .format(new Date(value));
  } catch {
    return value;
  }
}

const number = formatMetricNumber;
const percent = formatMetricPercent;
const hours = (value) => number(value, ' ч');
const minutes = (value) => number(value, ' мин');
const fraction = (count, total) => number(count) + ' из ' + number(total);
const yesNo = (value) => value ? 'Да' : 'Нет';

export function getReportSummary(metrics = {}) {
  const {
    team_engagement: team, pr_first_response_time: response, mutual_pr_review: review,
    stale_branches: branches, sprint_commits_counts: commits, changes_volume_distribution: changes,
    commits_quality: quality, repository_cleanliness: clean, readme_analyse: readme,
    regularity_heatmap: regularity, deadline_activity: activity, github_issues_contribution: issues,
    pull_request_flow: flow, github_actions_ci: ci, git_history_signals: history, developer_ratings: rating,
  } = metrics || {};
  const deadline = activity?.deadline_proximity;
  const night = activity?.time_windows?.night_rush_03_06;

  return [
    ['team_engagement', 'Активные участники', team, fraction(team?.active_members_count, team?.total_team_members), percent(team?.engagement_percent) + ' команды'],
    ['pr_first_response_time', 'Первый отклик на PR', response, hours(response?.median_response_time_hours), fraction(response?.answered_prs_count, response?.total_prs_in_sprint) + ' с ответом'],
    ['mutual_pr_review', 'PR с ревью', review, percent(review?.reviewed_prs_share_percent), fraction(review?.reviewed_prs_count, review?.total_prs_checked) + ' PR'],
    ['stale_branches', 'Неактивные ветки', branches, number(branches?.stale_branches_count), 'Порог · ' + number(branches?.stale_days_threshold, ' дн.')],
    ['sprint_commits_counts', 'Коммиты', commits, number(commits)],
    ['changes_volume_distribution', 'Объём изменений', changes, number(changes?.total_changed_chars), 'Изменённые символы'],
    ['commits_quality', 'Осмысленные сообщения коммитов', quality, percent(quality?.quality_percent), fraction(quality?.meaningful_commits, quality?.total_evaluated_commits)],
    ['repository_cleanliness', 'Чистота репозитория', clean, percent(clean?.cleanliness_percent), 'Коммитов с нарушениями · ' + number(clean?.dirty_commits_count)],
    ['readme_analyse', 'Полнота README', readme, percent(readme?.completeness_percent), readme?.has_readme ? readme.file_name : 'README отсутствует'],
    ['regularity_heatmap', 'Регулярность работы', regularity, number(regularity?.regularity_coefficient), 'Активных дней · ' + number(regularity?.active_days_count)],
    ['deadline_activity', deadline ? 'Коммиты за 24 часа до дедлайна' : 'Коммиты с 03:00 до 06:00', activity,
      number(deadline ? deadline.last_24h_commits : night?.commits_count),
      percent(deadline ? deadline.last_24h_share_percent : night?.share_percent) + ' коммитов'],
    ['github_issues_contribution', 'Задачи за период', issues, number(issues?.issues_in_period_count), 'Просрочено · ' + number(issues?.overdue_open_issues_count)],
    ['pull_request_flow', 'Открытые за период PR', flow, number(flow?.pull_requests_count), 'Слито · ' + number(flow?.merged_count)],
    ['github_actions_ci', 'Успешные запуски CI', ci, percent(ci?.success_rate_percent), fraction(ci?.successful_runs_count, ci?.completed_runs_count) + ' завершённых'],
    ['git_history_signals', 'Авторы коммитов', history, number(history?.authors_count), 'Merge-коммитов · ' + number(history?.merge_commits_count)],
    ['developer_ratings', 'Разработчики в рейтинге', rating, number(rating?.developers.length), 'Формула ' + rating?.formula_version],
  ].map(([key, name, data, value, note]) => ({
    key, name, available: data != null, value: data == null ? '—' : value, note: data == null ? 'Нет данных' : note,
  }));
}

const categoryNames = {
  code: 'Код', tests: 'Тесты', docs: 'Документация', config: 'Конфигурация', other: 'Прочее',
  dependencies: 'Зависимости', virtual_envs: 'Виртуальные окружения',
  cache_and_build: 'Кеш и сборка', os_and_ide: 'Файлы ОС и IDE', secrets: 'Секреты и настройки окружения',
};
const readmeSections = {
  has_description: 'Описание проекта',
  has_install_and_run: 'Установка и запуск',
  has_structure_overview: 'Структура проекта',
};
const artifactNames = { readme: 'README', contributing: 'CONTRIBUTING', gitignore: '.gitignore', license: 'Лицензия', tests: 'Тесты' };
const windowNames = { daytime_09_23: '09:00–23:00', night_rush_03_06: '03:00–06:00', other_hours: 'Другие часы' };
const ratingParts = { issue_delivery: 'Выполнение задач', pr_merge_rate: 'Слияние PR', peer_review: 'Ревью коллег' };
const ratingStatuses = { complete: 'Полный', provisional: 'Предварительный', insufficient_data: 'Недостаточно данных' };
const pullStates = { open: 'Открыт', closed: 'Закрыт', merged: 'Слит' };
const activityName = (row) => row.github_login ? '@' + row.github_login : row.name;

function table(title, columns, items = []) {
  return {
    title,
    headings: columns.map(([label]) => label),
    rows: items.map((item) => columns.map(([, field]) => {
      const value = typeof field === 'function' ? field(item) : item[field];
      if (typeof value === 'boolean') return yesNo(value);
      if (typeof value === 'number') return number(value);
      return value ?? '—';
    })),
  };
}

function fieldsTable(title, rows) {
  return { title, headings: ['Показатель', 'Значение'], rows };
}

function namedFields(title, object, labels, format) {
  return fieldsTable(title, Object.entries(object || {}).map(([key, value]) => [labels[key] || key, format(value)]));
}

function timeHeatmap(points) {
  const days = new Map();
  for (const point of points || []) {
    if (!days.has(point.day_name)) days.set(point.day_name, Array(24).fill('—'));
    days.get(point.day_name)[point.hour] = number(point.commits_count);
  }
  return {
    title: 'Коммиты по дням недели и часам',
    headings: ['День', ...Array.from({ length: 24 }, (_, hour) => String(hour).padStart(2, '0'))],
    rows: Array.from(days, ([day, counts]) => [day, ...counts]),
    heatmap: true,
  };
}

export function getReportDetails(metrics) {
  const {
    changes_volume_distribution: changes, commits_quality: quality, repository_cleanliness: clean,
    readme_analyse: readme, regularity_heatmap: regularity, deadline_activity: activity,
    team_engagement: team, stale_branches: branches, pr_first_response_time: response,
    mutual_pr_review: review, github_issues_contribution: issues, pull_request_flow: flow,
    github_actions_ci: ci, git_history_signals: history, developer_ratings: rating,
  } = metrics;
  const deadline = activity?.deadline_proximity;
  const timeZone = regularity?.timezone || 'UTC';
  const date = (value) => formatTimestamp(value, timeZone);

  return [
    table('Изменения по авторам', [
      ['Автор', 'author'], ['Изменено символов', 'changed_chars'], ['Доля', (row) => percent(row.share_percent)],
    ], changes?.authors),
    fieldsTable('Качество сообщений', quality ? [
      ['Проверено коммитов', number(quality.total_evaluated_commits)],
      ['Conventional Commits', number(quality.conventional_commits_count)],
    ] : []),
    table('Примеры сообщений к коммитам', [
      ['Коммит', 'hash'], ['Автор', 'author'], ['Сообщение', 'message'], ['Причина замечания', 'reason'],
    ], quality?.bad_examples),
    namedFields('Нарушения по категориям', clean?.violations_by_category, categoryNames, number),
    table('Примеры нежелательных файлов', [
      ['Файл', 'file_path'], ['Категория', (row) => categoryNames[row.category] || row.category],
      ['Коммит', 'hash'], ['Автор', 'author'],
    ], clean?.dirty_examples),
    namedFields('Проверки README', readme?.checks, readmeSections, yesNo),
    fieldsTable('Регулярность коммитов', regularity ? [
      ['Часовой пояс', regularity.timezone],
      ['Пиковый день', regularity.peak_weekday || '—'],
    ] : []),
    table('Коммиты по дням недели', [
      ['День', 'day_name'], ['Коммиты', 'commits_count'], ['Доля', (row) => percent(row.share_percent)],
    ], regularity?.by_weekday),
    table('Коммиты по календарным дням', [
      ['Дата', 'date'], ['Коммиты', 'commits_count'],
    ], regularity?.daily_timeline),
    timeHeatmap(regularity?.heatmap_2d),
    table('Коммиты по датам', [['Дата', 'date'], ['Коммиты', 'commits_count']], regularity?.daily_timeline),
    table('Время работы', [
      ['Интервал', ([key]) => windowNames[key] || key],
      ['Коммиты', ([, value]) => value.commits_count],
      ['Доля', ([, value]) => percent(value.share_percent)],
    ], Object.entries(activity?.time_windows || {})),
    fieldsTable('Близость к дедлайну', deadline ? [
      ['Дедлайн', date(deadline.deadline_team_tz)],
      ['Коммиты за 24 ч', number(deadline.last_24h_commits) + ' · ' + percent(deadline.last_24h_share_percent)],
      ['Коммиты за 6 ч', number(deadline.last_6h_commits) + ' · ' + percent(deadline.last_6h_share_percent)],
      ['В среднем до дедлайна', hours(deadline.avg_hours_before_deadline)],
      ['Последний коммит до дедлайна', hours(deadline.closest_commit_hours_before_deadline)],
    ] : []),
    table('Участие в работе', [
      ['Участник', activityName], ['Активен', 'is_active'], ['Коммиты', 'has_commit'],
      ['PR', 'has_pr'], ['Комментарии или ревью', 'has_comment_or_review'],
    ], team?.members),
    table('Детали по неактивным веткам', [
      ['Ветка', 'branch_name'], ['Последний коммит', 'last_commit_sha'],
      ['Дата последнего коммита', (row) => date(row.last_commit_date)],
      ['Последний автор', 'last_author'], ['Дни без активности', 'days_inactive'],
    ], branches?.stale_branches),
    fieldsTable('Скорость первого ответа', response ? [
      ['Среднее время', hours(response.average_response_time_hours)],
      ['Медиана', hours(response.median_response_time_hours)],
      ['PR без ответа', number(response.unanswered_prs_count)],
    ] : []),
    table('Первый ответ по PR', [
      ['PR', 'pr_number'], ['Название', 'title'], ['Автор', 'author'],
      ['Ответил', 'responder'], ['Время ответа', (row) => hours(row.response_time_hours)],
    ], response?.prs),
    fieldsTable('Взаимное ревью', review ? [
      ['Участники, проводившие ревью', fraction(review.reviewers_count, review.total_team_members)],
      ['Доля участников, проводивших ревью', percent(review.mutual_review_share_percent)],
    ] : []),
    table('Ревью по участникам', [
      ['Участник', activityName], ['Проверено PR', 'reviewed_prs_count'],
    ], review?.members),
    fieldsTable('Сводка по задачам', issues ? [
      ['Задачи без оценки', number(issues.unestimated_issues_count)],
      ['Задачи со связанными PR', number(issues.linked_issues_count)],
      ['Открытые просроченные задачи', number(issues.overdue_open_issues_count)],
    ] : []),
    table('Вклад по задачам GitHub', [
      ['Участник', activityName], ['Назначено', 'assigned_issues_count'], ['Завершено', 'completed_issues_count'],
      ['Баллы назначенных задач', 'estimated_points_assigned'], ['Баллы завершённых задач', 'estimated_points_completed'],
      ['Выполнение', (row) => percent(row.completion_percent)], ['Связано с PR', 'linked_pr_issues_count'],
      ['Просрочено', 'overdue_open_issues_count'], ['Среднее время жизни', (row) => hours(row.average_lifetime_hours)],
    ], issues?.members),
    fieldsTable('Сводка по PR', flow ? [
      ['Закрыто без слияния', number(flow.closed_without_merge_count)],
      ['Среднее время до слияния', hours(flow.average_cycle_time_hours)],
      ['Медианное время до слияния', hours(flow.median_cycle_time_hours)],
      ['В среднем изменено файлов', number(flow.average_changed_files)],
      ['В среднем добавлено строк', number(flow.average_additions)],
    ] : []),
    table('Поток PR', [
      ['PR', 'pr_number'], ['Название', 'title'], ['Автор', 'author'], ['Статус', (row) => pullStates[row.state] || row.state],
      ['Время до слияния', (row) => hours(row.cycle_time_hours)], ['Добавлено', 'additions'], ['Удалено', 'deletions'],
      ['Файлы', 'changed_files'], ['Коммиты', 'commits_count'], ['Ревью', 'review_submissions_count'],
    ], flow?.pull_requests),
    fieldsTable('Результаты GitHub Actions', ci ? [
      ['Запусков всего', number(ci.runs_count)],
      ['Неуспешных', number(ci.failed_runs_count)],
      ['Средняя длительность', minutes(ci.average_duration_minutes)],
    ] : []),
    table('Процессы GitHub Actions', [
      ['Процесс', 'workflow_name'], ['Запуски', 'runs_count'], ['Успешно', 'success_count'], ['Ошибки', 'failure_count'],
      ['Доля успеха', (row) => percent(row.success_rate_percent)], ['Средняя длительность', (row) => minutes(row.average_duration_minutes)],
    ], ci?.workflows),
    fieldsTable('История Git', history ? [
      ['Пользователи, записавшие коммиты', number(history.committers_count)],
      ['Несовпадения автора и коммиттера', number(history.author_committer_mismatch_count)],
      ['Коммиты слияния', number(history.merge_commits_count)],
      ['Коммиты отмены', number(history.revert_commits_count)],
    ] : []),
    namedFields('Категории изменённых файлов', history?.files_by_category, categoryNames, number),
    namedFields('Содержимое репозитория', history?.repository_artifacts, artifactNames, yesNo),
    table('Чаще всего изменяемые файлы', [
      ['Файл', 'file_path'], ['Коммиты', 'commits_count'], ['Изменено строк', 'changed_lines'],
    ], history?.hot_files),
    table('Рейтинг разработчиков', [
      ['Место', 'rank'], ['Разработчик', activityName], ['Баллы из ' + number(rating?.score_scale), 'rating_100'],
      ['Покрытие', (row) => percent(row.data_coverage_percent)],
      ['Статус', (row) => ratingStatuses[row.rating_status] || row.rating_status],
    ], rating?.developers),
    namedFields('Веса компонентов рейтинга', rating?.weights, ratingParts, (value) => percent(value * 100)),
    table('Компоненты рейтинга', [
      ['Разработчик', activityName], ['Компонент', (row) => ratingParts[row.key] || row.key],
      ['Вес', (row) => percent(row.weight * 100)], ['Балл', 'score_100'],
      ['Числитель', 'numerator'], ['Знаменатель', 'denominator'],
    ], rating?.developers.flatMap((developer) => developer.components.map((component) => ({
      ...component, github_login: developer.github_login,
    })))),
  ].filter((detail) => detail.rows.length > 0);
}

export function getReportPassport(analysis, summary, demo = false) {
  if (demo) {
    return [
      ['Источник', 'Т1 Код · демо'],
      ['Репозиторий', analysis.repository],
      ['Ветка', analysis.branch],
      ['Хэш снимка', analysis.commit || 'Не указан'],
      ['Часовой пояс', 'UTC+5'],
      ['Покрытие', fraction(summary.length, summary.length) + ' метрик'],
    ];
  }
  const result = analysis.result;
  const timezone = result?.metrics_result?.regularity_heatmap?.timezone || result?.timezone || analysis.timezone || 'UTC';
  return [
    ['Репозиторий', result?.repo_url || analysis.repository || '—'],
    ['Ветка', result?.branch || '—'],
    ['Часовой пояс', timezone],
    ['Создан', formatTimestamp(result?.created_at, timezone)],
    ['Завершён', formatTimestamp(result?.completed_at, timezone)],
    ['Покрытие', fraction(summary.filter((row) => row.available).length, summary.length) + ' метрик'],
  ];
}

export function downloadReportCsv(analysis, teamName, demo = false) {
  const metrics = analysis.result?.metrics_result;
  if (!demo && !metrics) return;
  const summary = demo ? demoMetrics : getReportSummary(metrics);
  const escape = (value) => {
    const text = String(value ?? '');
    const safe = /^[\t\r\n]|^\s*[=+\-@]/.test(text) ? "'" + text : text;
    return '"' + safe.replace(/"/g, '""') + '"';
  };
  const rows = [
    [demo ? 'DevPulse — демонстрационный отчёт' : 'DevPulse — отчёт'],
    ['Проект', analysis.projectName],
    ['Команда', teamName],
    ['Период', demo ? formatPeriod(analysis) : formatAnalysisPeriod(analysis)],
    ...getReportPassport(analysis, summary, demo),
    [],
    ['Метрика', 'Значение', ...(!demo ? ['Примечание'] : [])],
    ...summary.map((metric) => [metric.name, metric.value, ...(!demo ? [metric.note] : [])]),
    ...(!demo ? getReportDetails(metrics).flatMap(({ title, headings, rows: detailRows }) => [
      [], [title], headings, ...detailRows,
    ]) : []),
  ];
  const csv = '\uFEFF' + rows.map((row) => row.map(escape).join(';')).join('\r\n');
  const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8;' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = demo
    ? 'devpulse-report-' + analysis.startDate + '-' + analysis.endDate + '.csv'
    : 'devpulse-report-' + analysis.result.id + '.csv';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
