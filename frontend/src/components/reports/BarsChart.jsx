import { Bar, BarChart, CartesianGrid, LabelList, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { AXIS, GRID, SERIES } from '../../config/reports.js'

// Bars on one axis (never two scales). series: [{ key, label }] in fixed colour order, so a
// series keeps its colour whatever else is shown. horizontal = category labels on the left.
// Legend text stays in the text colour; the square beside it carries the series colour.
// No grow-in animation (it needs animation frames; a dashboard reads better still).
// One series: no legend (the card title names it) and a value label on each bar.
export default function BarsChart({ data, category, series, horizontal = false, height, format = (v) => v, domain }) {
  const single = series.length === 1
  const h = height || (horizontal ? Math.max(160, data.length * (single ? 30 : 44) + 40) : 260)
  const radius = horizontal ? [0, 4, 4, 0] : [4, 4, 0, 0]
  return (
    <div style={{ height: h }} className="w-full min-w-0">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} layout={horizontal ? 'vertical' : 'horizontal'} margin={{ top: 8, right: single ? 36 : 12, bottom: 4, left: 4 }} barGap={2} barCategoryGap={horizontal ? 6 : '20%'}>
          <CartesianGrid stroke={GRID} horizontal={!horizontal} vertical={horizontal} />
          {horizontal ? (
            <>
              <XAxis type="number" {...AXIS} allowDecimals={false} domain={domain || [0, 'auto']} />
              <YAxis type="category" dataKey={category} width={112} {...AXIS} interval={0} />
            </>
          ) : (
            <>
              <XAxis dataKey={category} {...AXIS} interval={0} />
              <YAxis {...AXIS} allowDecimals={false} width={36} domain={domain || [0, 'auto']} />
            </>
          )}
          <Tooltip cursor={{ fill: 'rgba(100,116,139,0.08)' }} formatter={(v, name) => [format(v), name]} contentStyle={{ borderRadius: 6, borderColor: '#e2e8f0', fontSize: 12 }} />
          {!single && <Legend wrapperStyle={{ fontSize: 12, color: '#475569' }} iconType="square" itemSorter={null} formatter={(value) => <span style={{ color: '#334155' }}>{value}</span>} />}
          {series.map((s, i) => (
            <Bar key={s.key} dataKey={s.key} name={s.label} fill={SERIES[i % SERIES.length]} isAnimationActive={false} radius={radius} maxBarSize={horizontal ? 18 : 28} stroke="#fff" strokeWidth={1}>
              {single && <LabelList dataKey={s.key} position={horizontal ? 'right' : 'top'} formatter={format} style={{ fill: '#334155', fontSize: 11 }} />}
            </Bar>
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
