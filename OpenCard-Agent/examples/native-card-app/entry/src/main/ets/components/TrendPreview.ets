import { EMPTY_TREND, TrendCard, TrendPoint, trendHigh, trendLow, trendPath } from '../model/TrendCard';

@Component
export struct TrendPreview {
  @Prop card: TrendCard = EMPTY_TREND;
  @Prop desktopPreview: boolean = false;
  @Prop previewSize: string = '4x4';
  private metric(value: number): number { return this.desktopPreview ? this.getUIContext().px2vp(value) : value; }

  build() {
    Column({ space: this.metric(7) }) {
      if (this.previewSize !== '4x4') {
        Row({ space: 10 }) {
          Column({ space: 5 }) {
            Text(this.card.title).fontSize(13).fontWeight(FontWeight.Bold).fontColor('#162C2A').maxLines(2)
            Blank().layoutWeight(1)
            if (this.card.points.length > 0) {
              Text(this.card.points[this.card.points.length - 1].value === null ? '未记录' :
                this.card.points[this.card.points.length - 1].value!.toString())
                .fontSize(this.previewSize === '2x2' ? 26 : 23).fontWeight(FontWeight.Bold)
                .fontColor('#14695A').maxLines(1).minFontSize(14).maxFontSize(26).heightAdaptivePolicy(TextHeightAdaptivePolicy.MIN_FONT_SIZE_FIRST)
              Text(this.card.unit + ' · ' + this.card.points[this.card.points.length - 1].label)
                .fontSize(10).fontColor('#526863').maxLines(2)
            }
          }.width(this.previewSize === '2x2' ? '100%' : 82).height('100%').alignItems(HorizontalAlign.Start)
          if (this.previewSize === '2x4') {
            Column({ space: 5 }) {
              Shape() {
                Path().commands('M0 5 H240 M0 60 H240 M0 115 H240').stroke('#CEE1DB').strokeWidth(0.7).fill('none')
                Path().commands(trendPath(this.card)).stroke('#237E6B').strokeWidth(2.5).fill('none')
              }.viewPort({ x: '0px', y: '0px', width: '240px', height: '120px' }).width('100%').layoutWeight(1)
              Row({ space: 1 }) {
                ForEach(this.card.points, (point: TrendPoint) => {
                  Column({ space: 2 }) {
                    Text(point.label).fontSize(8).fontColor('#526863').maxLines(2)
                    Text(point.value === null ? '—' : point.value.toString()).fontSize(9).fontColor('#14695A').maxLines(1)
                  }.layoutWeight(1)
                }, (point: TrendPoint) => point.label)
              }.width('100%')
            }.height('100%').layoutWeight(1)
          }
        }.width('100%').height('100%')
      } else {
        Text(this.card.title).fontSize(this.metric(22)).fontWeight(FontWeight.Bold).fontColor('#162C2A').maxLines(2)
        if (this.card.points.length > 0) {
          Text('单位：' + this.card.unit + ' · ' + this.card.sourceLabel).fontSize(this.metric(11)).fontColor('#526863').maxLines(2)
          Row({ space: this.metric(8) }) {
            Text(this.card.points[this.card.points.length - 1].value === null ? '未记录' :
              this.card.points[this.card.points.length - 1].value!.toString())
              .fontSize(this.metric(34)).fontWeight(FontWeight.Bold).fontColor('#14695A')
            Text(this.card.points[this.card.points.length - 1].label).fontSize(this.metric(13)).fontColor('#526863')
          }.alignItems(VerticalAlign.Bottom)
          Blank().layoutWeight(1)
          Row({ space: this.metric(5) }) {
            Column() {
              Text(trendHigh(this.card).toString()).fontSize(this.metric(10)).fontColor('#526863')
              Text(trendLow(this.card).toString()).fontSize(this.metric(10)).fontColor('#526863')
            }.width(this.metric(32)).height('100%').justifyContent(FlexAlign.SpaceBetween)
            Shape() {
              Path().commands('M0 5 H240 M0 60 H240 M0 115 H240').stroke('#CEE1DB').strokeWidth(0.7).fill('none')
              Path().commands(trendPath(this.card)).stroke('#237E6B').strokeWidth(2.5).fill('none')
            }.viewPort({ x: '0px', y: '0px', width: '240px', height: '120px' }).layoutWeight(1).height('100%')
          }.width('100%').aspectRatio(2.2)
          Blank().layoutWeight(1)
          Row({ space: this.metric(2) }) {
            ForEach(this.card.points, (point: TrendPoint) => {
              Column({ space: this.metric(2) }) {
                Text(point.label).fontSize(this.metric(10)).fontColor('#526863').maxLines(2)
                Text(point.value === null ? '未记录' : point.value.toString()).fontSize(this.metric(11)).fontColor('#14695A')
              }.layoutWeight(1)
            }, (point: TrendPoint) => point.label)
          }.width('100%').padding({ left: this.metric(37) })
          ForEach(this.card.details, (text: string) => {
            Text(text).fontSize(this.metric(11)).fontColor('#526863').maxLines(2)
          }, (text: string) => text)
        }
      }
    }.width('100%').height('100%').padding(this.metric(this.previewSize === '4x4' ? 16 : 12)).alignItems(HorizontalAlign.Start)
      .backgroundColor('#EEF8F4').borderRadius(this.metric(22)).clip(true)
  }
}
