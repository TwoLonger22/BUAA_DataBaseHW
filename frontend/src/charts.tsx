import { useEffect, useRef } from 'react';
import * as echarts from 'echarts/core';
import {
  BarChart,
  LineChart,
  PieChart,
  RadarChart,
  SankeyChart,
  HeatmapChart,
  ScatterChart,
} from 'echarts/charts';
import {
  GridComponent,
  LegendComponent,
  TooltipComponent,
  VisualMapContinuousComponent,
  GeoComponent,
  RadarComponent,
} from 'echarts/components';
import { SVGRenderer } from 'echarts/renderers';
import type { EChartsOption } from 'echarts';

echarts.use([
  BarChart,
  LineChart,
  PieChart,
  RadarChart,
  SankeyChart,
  HeatmapChart,
  ScatterChart,
  GridComponent,
  LegendComponent,
  TooltipComponent,
  VisualMapContinuousComponent,
  GeoComponent,
  RadarComponent,
  SVGRenderer,
]);
export const palette = [
  '#28677f',
  '#d69a52',
  '#71a89f',
  '#8496b4',
  '#b19bba',
  '#99b9c6',
  '#b69572',
];
export const chartTheme = {
  color: palette,
  textStyle: {
    fontFamily: 'Inter, "PingFang SC", "Microsoft YaHei", sans-serif',
    color: '#344b57',
  },
  categoryAxis: {
    axisLine: { lineStyle: { color: '#d3dce0' } },
    axisLabel: { color: '#52646f' },
    axisTick: { show: false },
  },
  valueAxis: {
    axisLabel: { color: '#697983' },
    splitLine: { lineStyle: { color: '#e8edf0', type: 'dashed' } },
  },
  legend: { textStyle: { color: '#50636e' } },
  tooltip: { backgroundColor: '#fff', borderColor: '#d9e3e7', textStyle: { color: '#183746' } },
};
echarts.registerTheme('seichi', chartTheme);
export const registerMap = echarts.registerMap;
export function Chart({
  option,
  height = 320,
  onClick,
}: {
  option: EChartsOption;
  height?: number;
  onClick?: (event: any) => void;
}) {
  const node = useRef<HTMLDivElement>(null),
    instance = useRef<echarts.EChartsType | null>(null),
    click = useRef(onClick);
  click.current = onClick;
  useEffect(() => {
    const element = node.current;
    if (!element) return;
    const chart = echarts.init(element, 'seichi', { renderer: 'svg' });
    instance.current = chart;
    chart.on('click', (param) => click.current?.(param));
    const observer = new ResizeObserver(() => chart.resize());
    observer.observe(element);
    return () => {
      observer.disconnect();
      chart.dispose();
      instance.current = null;
    };
  }, []);
  useEffect(() => {
    instance.current?.setOption({ animationDuration: 180, ...option }, true);
  }, [option]);
  return <div className="chart-view" ref={node} style={{ height, width: '100%', minWidth: 0 }} />;
}
