import { useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, Award, Check, CircleX, Clock3, Trophy } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, useOutletContext, useSearchParams } from 'react-router-dom'
import { Badge, Empty, Field, Header, Notice, Pagination, Panel, QueryState, SearchBox, SelectFilter, Table, useAction, useFilters } from '../components/ui'
import { api, useApi, usePage, withParams } from '../lib/api'
import type { Course, CourseGrade, CoursePerformance, Group, PerformanceReport, User } from '../lib/types'

const points = (value: number | null | undefined) => value == null ? '—' : value.toLocaleString('uk-UA', { maximumFractionDigits: 2 })
const size = 12

function Metric({ title, value, icon: Icon, tone = 'teal' }: {
  title: string; value: string | number; icon: typeof Trophy; tone?: string
}) {
  return <div className="metric"><div className={`metric-icon ${tone}`}><Icon size={19}/></div>
    <div><span>{title}</span><strong>{value}</strong></div></div>
}

function Values({ items }: { items: { title: string; value: number | null | undefined }[] }) {
  return <div className="performance-values">{items.map(item => <div key={item.title}>
    <span>{item.title}</span><strong>{points(item.value)}</strong></div>)}</div>
}

function FinalGradeForm({ row }: { row: CoursePerformance }) {
  const [score, setScore] = useState(row.final_grade?.score == null ? '' : String(row.final_grade.score))
  const [comment, setComment] = useState(row.final_grade?.comment ?? '')
  const action = useAction()
  const cache = useQueryClient()
  const save = async (value: number | null) => {
    await api<CourseGrade>(`/courses/${row.course_id}/students/${row.student_id}/grade`, 'PUT', { score: value, comment: value === null ? '' : comment })
    await cache.invalidateQueries()
    if (value === null) { setScore(''); setComment('') }
  }
  return <form className="stack performance-grade-form" onSubmit={(event: FormEvent) => {
    event.preventDefault()
    void action.run(() => save(Number(score)), 'Підсумкову оцінку збережено.')
  }}>
    <p className="muted">Середній бал за відповіді — {points(row.average_score)}. Підсумкову оцінку ви виставляєте окремо.</p>
    <Field label="Підсумкова оцінка (0–100)">
      <input type="number" min={0} max={100} step={0.01} required value={score} onChange={event => setScore(event.target.value)}/>
    </Field>
    <Field label="Коментар до підсумкової оцінки"><textarea rows={2} maxLength={3000} value={comment} onChange={event => setComment(event.target.value)}/></Field>
    {action.error && <Notice>{action.error}</Notice>}{action.success && <Notice success>{action.success}</Notice>}
    <div className="button-row"><button className="button primary" disabled={action.pending || !score}>Зберегти підсумкову оцінку</button>
      {row.final_grade && <button type="button" className="button secondary" disabled={action.pending}
        onClick={() => void action.run(() => save(null), 'Підсумкову оцінку скасовано.')}>Скасувати оцінку</button>}</div>
  </form>
}

function Answers({ row }: { row: CoursePerformance }) {
  return row.answers.length ? <Table headings={['Питання', 'Рішення викладача', 'Бал викладача', 'Автоматичний індекс']}>
    {row.answers.map(answer => <tr key={answer.question_id}>
      <td><Link className="row-link" to={`/submissions/${answer.submission_id}`}>{answer.question_text}</Link>
        {answer.graded_submission_id !== null && answer.graded_submission_id !== answer.submission_id &&
          <small><Link to={`/submissions/${answer.graded_submission_id}`}>Бал попередньої оціненої спроби</Link></small>}</td>
      <td>{answer.decision ? <Badge value={{ approved: 'correct', partial: 'partial', rejected: 'incorrect' }[answer.decision]}/>
        : row.results_hidden ? 'Приховано' : 'Очікує рішення'}</td>
      <td>{points(answer.score)}{answer.score_from_legacy_decision && <small>За попереднім рішенням</small>}</td>
      <td>{answer.automatic_score == null ? '—' : `${points(answer.automatic_score)}%`}
        {answer.automatic_category && <small><Badge value={answer.automatic_category}/></small>}</td>
    </tr>)}
  </Table> : <Empty text="Відповідей на питання цієї дисципліни ще немає."/>
}

export function Performance() {
  const user = useOutletContext<User>()
  const staff = user.role !== 'student'
  const [params] = useSearchParams()
  const filters = useFilters({ course_id: params.get('course_id') ?? '', student_id: staff ? params.get('student_id') ?? '' : '' })
  const course = filters.values.course_id
  const selectedStudent = staff ? filters.values.student_id : ''
  const courses = usePage<Course>('/courses', { limit: 100 })
  const groups = usePage<Group>(`/courses/${course}/groups`, { limit: 100 }, staff && Boolean(course))
  const query = useApi<PerformanceReport>(withParams('/reports/performance', {
    ...filters.values, student_id: staff ? selectedStudent : '', offset: filters.offset, limit: size,
  }), true, 15_000)
  const data = query.data, summary = data?.summary
  const title = selectedStudent && data?.items[0] ? `Успішність: ${data.items[0].student_name}` : 'Рейтинг успішності'
  return <>
    <Header title={title} eyebrow={staff ? 'УСПІШНІСТЬ СТУДЕНТІВ' : 'МОЯ УСПІШНІСТЬ'}
      subtitle={staff ? 'Оцінки й результати студентів призначених вам дисциплін.' : `${user.full_name}. Ваші оцінки, результати за дисциплінами та статистика помилок.`}
      action={selectedStudent ? <button className="button secondary" onClick={() => filters.set('student_id', '')}><ArrowLeft size={16}/> До рейтингу</button> : undefined}/>
    <div className="filterbar">
      <SelectFilter label="Дисципліна" empty={staff ? 'Усі мої дисципліни' : 'Усі дисципліни'} value={course}
        onChange={value => { filters.set('course_id', value); filters.set('group_id', ''); filters.set('student_id', '') }}
        options={courses.data?.items.map(item => ({ value: item.id, label: item.name })) ?? []}/>
      {staff && course && <SelectFilter label="Група" empty="Усі групи" value={filters.values.group_id}
        onChange={value => { filters.set('group_id', value); filters.set('student_id', '') }}
        options={groups.data?.items.map(item => ({ value: item.id, label: item.name })) ?? []}/>}
      {staff && !selectedStudent && <SearchBox value={filters.values.q} onChange={value => filters.set('q', value)} placeholder="Ім’я або прізвище студента"/>}
    </div>
    <QueryState pending={query.isPending} error={query.error}/>
    <div className="stats performance-stats">
      <Metric title="Правильні відповіді" value={summary?.correct ?? '—'} icon={Check}/>
      <Metric title="Частково правильні" value={summary?.partial ?? '—'} icon={Clock3} tone="amber"/>
      <Metric title="Неправильні відповіді" value={summary?.incorrect ?? '—'} icon={CircleX} tone="rose"/>
      <Metric title="Середній бал" value={points(summary?.average_score)} icon={Trophy}/>
    </div>
    <div className="dashboard-grid equal">
      <Panel title="Бали викладача" subtitle="Шкала 0–100, за останніми оціненими спробами"><div className="panel-body stack">
        <Values items={[
          { title: 'Мінімальний бал', value: summary?.minimum_score },
          { title: 'Максимальний бал', value: summary?.maximum_score },
          { title: staff ? 'Середній бал студентів' : 'Середній за дисциплінами', value: summary?.course_average },
        ]}/>
        <p className="muted">{staff ? 'Оцінено відповідей' : 'Оцінено питань'}: {summary?.reviewed_questions ?? '—'} · Надіслано спроб: {summary?.attempts ?? '—'} · Нові спроби без рішення: {summary?.pending_questions ?? '—'}.</p>
        <p>Середня підсумкова оцінка: <strong>{points(summary?.final_grade_average)}</strong></p>
      </div></Panel>
      <Panel title="Автоматичні показники" subtitle="Індекс відповідності, окремо від оцінок викладача"><div className="panel-body stack">
        <Values items={[
          { title: 'Мінімальний індекс, %', value: summary?.automatic_minimum },
          { title: 'Максимальний індекс, %', value: summary?.automatic_maximum },
          { title: 'Середній індекс, %', value: summary?.automatic_average },
        ]}/>
        <p className="muted">Доступних автоматичних результатів: {summary?.automatic_count ?? '—'}. Вони не додаються до балів викладача.</p>
      </div></Panel>
    </div>
    <Panel title={staff ? 'Рейтинг студентів за дисциплінами' : 'Мої результати за дисциплінами'}
      subtitle={staff ? 'Місце визначається середнім балом у межах дисципліни. Однакові бали мають однакове місце.' : 'Середній бал за питання та окрема підсумкова оцінка викладача'}>
      {data && (data.items.length ? <div className={`performance-table ${staff ? 'staff-performance' : ''}`}>
        <Table headings={staff ? ['Місце', 'Студент', 'Дисципліна', 'Прав. / частк. / неправ.', 'Мін. / макс.', 'Середній бал', 'Підсумкова оцінка', '']
          : ['Дисципліна', 'Прав. / частк. / неправ.', 'Мін. / макс.', 'Середній бал', 'Підсумкова оцінка', 'Оцінені питання']}>
          {data.items.map(row => <tr key={`${row.course_id}-${row.student_id}`}>
            {staff && <><td><span className={`performance-rank ${row.rank === 1 ? 'first' : ''}`}>{row.rank ?? '—'}</span></td><td><strong>{row.student_name}</strong><small>{row.group_name}</small></td></>}
            <td><Link className="row-link" to={`/courses/${row.course_id}`}>{row.course_name}</Link><small>{row.academic_year}</small>{row.results_hidden && <small>Результати приховано викладачем</small>}</td>
            <td>{row.results_hidden ? '—' : <span className="performance-counts"><b>{row.correct}</b> / <b>{row.partial}</b> / <b>{row.incorrect}</b></span>}</td>
            <td>{points(row.minimum_score)} / {points(row.maximum_score)}</td>
            <td><strong>{points(row.average_score)}</strong></td>
            <td>{row.final_grade ? <><strong>{points(row.final_grade.score)}</strong>{row.final_grade.comment && <small>{row.final_grade.comment}</small>}</> : row.results_hidden ? 'Приховано' : 'Не виставлена'}</td>
            {staff ? <td><button className="button tertiary" onClick={() => { filters.set('course_id', String(row.course_id)); filters.set('q', ''); filters.set('student_id', String(row.student_id)) }}>Детальніше</button></td>
              : <td>{row.reviewed_questions} / {row.available_questions}</td>}
          </tr>)}
        </Table>
      </div> : <Empty text={staff ? 'У вибраних дисциплінах немає активних студентів за цими фільтрами.' : 'Вас ще не зараховано до навчальних дисциплін.'}/>)}
      {data && <Pagination offset={filters.offset} limit={size} total={data.total} change={filters.setOffset}/>}
    </Panel>
    <Panel title="Статистика помилок" subtitle="Автоматичні сигнали за останніми доступними відповідями; їх перевіряє викладач"><div className="panel-body">
      {summary?.error_stats.length ? <div className="performance-errors">{summary.error_stats.map(error => <div key={error.code}>
        <div><span>{error.label}</span><strong>{error.count}</strong></div>
        <progress aria-label={error.label} value={error.count} max={summary.automatic_count || 1}/>
      </div>)}</div> : data && <Empty text={summary?.automatic_count ? 'Автоматичні сигнали помилок не зафіксовані.' : 'Ще немає доступних автоматичних результатів.'}/>}
    </div></Panel>
    {data && (!staff || selectedStudent) && data.items.map(row => <Panel key={`${row.course_id}-${row.student_id}`}
      title={row.course_name} subtitle={`${row.student_name} · ${row.group_name}`}>
      {row.results_hidden ? <div className="panel-body"><Notice>Викладач приховав результати цієї дисципліни.</Notice></div> : <>
        <details className="panel-body performance-details" open={Boolean(selectedStudent || course)}>
          <summary>Оцінки та результати за питаннями</summary><Answers row={row}/>
        </details>
        {staff && <div className="panel-body"><h3 className="performance-grade-title"><Award size={18}/> Підсумкова оцінка за дисципліну</h3>
          <FinalGradeForm key={`${row.course_id}-${row.student_id}`} row={row}/></div>}
      </>}
    </Panel>)}
    {data && <details className="performance-policy"><summary>Як розраховується рейтинг</summary><p>{data.grading_policy}</p>
      <p>{staff ? 'Показник «Середній бал студентів» — середнє зі значень рейтингових рядків, що відповідають фільтрам.' : 'Середній бал за дисциплінами — середнє з доступних середніх балів дисциплін.'} Порожній показник означає відсутність оцінки. Підсумкова оцінка з’являється після її виставлення викладачем. Статистика помилок може містити кілька сигналів для однієї відповіді.</p></details>}
  </>
}
