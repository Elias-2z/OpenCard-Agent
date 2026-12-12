import { TrendPreview } from '../../components/TrendPreview';
import { parseTrend } from '../../model/TrendCard';

const storage: LocalStorage = new LocalStorage();
@Entry(storage)
@Component
struct SleepTrendWidgetPage {
  @LocalStorageProp('trendJson') private trendJson: string = '';
  build() {
    Column() { TrendPreview({ card: parseTrend(this.trendJson) }) }.width('100%').height('100%')
  }
}
