import * as e from 'echarts/core';
import { CandlestickChart,LineChart,BarChart } from 'echarts/charts';
import { GridComponent,TooltipComponent,DataZoomComponent,LegendComponent,MarkLineComponent } from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';
e.use([CandlestickChart,LineChart,BarChart,GridComponent,TooltipComponent,DataZoomComponent,LegendComponent,MarkLineComponent,CanvasRenderer]);
window.echarts=e;
