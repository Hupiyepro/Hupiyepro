import {
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

const chartColors = [
  '#03440F',
  'rgba(3, 68, 15, 0.82)',
  'rgba(3, 68, 15, 0.68)',
  'rgba(3, 68, 15, 0.54)',
  'rgba(3, 68, 15, 0.40)',
  'rgba(3, 68, 15, 0.28)',
]

export function ScanActivityChart({ activity, theme }) {
  const isDark = theme === 'dark'
  const textColor = isDark ? '#a7baaE' : '#64748b'
  const tooltipBackground = isDark ? '#0d2115' : '#fff'
  const tooltipBorder = isDark ? '#31513a' : '#e8eee7'

  return (
    <div aria-label="Recorded scans by date" className="chart-area" role="img">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={activity} margin={{ top: 14, right: 12, left: -16, bottom: 0 }}>
          <CartesianGrid stroke={isDark ? '#264533' : '#edf1eb'} strokeDasharray="3 5" vertical={false} />
          <XAxis
            axisLine={false}
            dataKey="date"
            tick={{ fill: textColor, fontSize: 11 }}
            tickLine={false}
          />
          <YAxis
            allowDecimals={false}
            axisLine={false}
            tick={{ fill: textColor, fontSize: 11 }}
            tickLine={false}
            width={42}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: tooltipBackground,
              border: `1px solid ${tooltipBorder}`,
                borderRadius: 12,
                color: isDark ? '#e3ede6' : '#334235',
              fontSize: 12,
            }}
              labelStyle={{ color: isDark ? '#e3ede6' : '#334235', fontWeight: 600 }}
          />
          <Line
              activeDot={{ r: 5, fill: '#16a34a', stroke: isDark ? '#0d2115' : '#fff', strokeWidth: 3 }}
            dataKey="count"
              dot={{ r: 3.5, fill: '#16a34a', strokeWidth: 0 }}
            name="Verified scans"
              stroke="#16a34a"
            strokeWidth={2.5}
            type="monotone"
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

export function ProductStatusChart({ statusData, theme, totalProducts }) {
  const isDark = theme === 'dark'

  return (
    <div className="status-content">
      <div className="donut-chart">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={statusData}
              dataKey="value"
              innerRadius="66%"
              outerRadius="92%"
              paddingAngle={3}
              stroke="none"
            >
              {statusData.map((item, index) => (
                <Cell fill={chartColors[index]} key={item.name} />
              ))}
            </Pie>
            <Tooltip
              contentStyle={{
                backgroundColor: isDark ? '#0d2115' : '#fff',
                border: `1px solid ${isDark ? '#31513a' : '#e8eee7'}`,
                borderRadius: 12,
                color: isDark ? '#e3ede6' : '#334235',
                fontSize: 12,
              }}
              labelStyle={{ color: isDark ? '#FFFFFF' : '#0F172A', fontWeight: 600 }}
            />
          </PieChart>
        </ResponsiveContainer>
        <div className="donut-center">
          <strong>{totalProducts.toLocaleString()}</strong>
          <span>products</span>
        </div>
      </div>
      <ul className="status-legend">
        {statusData.map((item, index) => (
          <li key={item.name}>
            <span className="legend-name"><i style={{ backgroundColor: chartColors[index] }} />{item.name}</span>
            <strong>{item.value.toLocaleString()}</strong>
          </li>
        ))}
      </ul>
    </div>
  )
}
