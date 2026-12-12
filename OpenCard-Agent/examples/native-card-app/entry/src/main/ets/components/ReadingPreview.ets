import { CardSize, ReadingCard } from '../model/ReadingCard';
import { ReadingLayout, readingLayout } from '../model/ReadingLayout';

@Component
export struct ReadingPreview {
  @Prop card: ReadingCard = { title: '', completed: 0, total: 1 };
  @Prop previewSize: CardSize = '2×2';
  @Prop fillHost: boolean = false;
  @Prop initialHostWidth: number = 0;
  @Prop initialHostHeight: number = 0;
  @Prop desktopPreview: boolean = false;
  @State private hostWidth: number = 0;
  @State private hostHeight: number = 0;

  private layout(): ReadingLayout {
    return readingLayout(this.previewSize,
      this.desktopPreview || this.hostWidth <= 0 ? this.initialHostWidth : this.hostWidth,
      this.desktopPreview || this.hostHeight <= 0 ? this.initialHostHeight : this.hostHeight, this.card.total);
  }

  private previewMetric(value: number): number {
    if (!this.desktopPreview || this.initialHostWidth <= 0) {
      return value;
    }
    const width = this.hostWidth > 0 ? this.hostWidth : this.getUIContext().px2vp(this.initialHostWidth);
    return value * width / this.initialHostWidth;
  }

  @Builder
  private counter() {
    if (this.layout().stackCounter) {
      Column({ space: this.previewMetric(2) }) {
        Text(this.card.completed.toString()).fontSize(this.previewMetric(this.layout().counterSize))
          .fontWeight(FontWeight.Bold).fontColor('#68371E')
        Text('/ ' + this.card.total.toString() + ' 页').fontSize(this.previewMetric(this.layout().detailSize))
          .fontColor('#705645')
      }.alignItems(HorizontalAlign.Start)
    } else {
      Text() {
        Span(this.card.completed.toString()).fontSize(this.previewMetric(this.layout().counterSize))
          .fontWeight(FontWeight.Bold).fontColor('#68371E')
        Span(' / ' + this.card.total.toString() + ' 页').fontSize(this.previewMetric(this.layout().detailSize)).fontColor('#705645')
      }
    }
  }

  @Builder
  private gauge() {
    Progress({ value: this.card.completed, total: this.card.total, type: ProgressType.Linear })
      .width('100%')
      .style({ strokeWidth: this.previewMetric(this.layout().gaugeStroke), enableSmoothEffect: false })
      .color('#A75432')
      .backgroundColor('#EBD9C7')
  }

  build() {
    Column({ space: this.previewMetric(8) }) {
      Column({ space: this.previewMetric(5) }) {
        Text('阅读进度').fontSize(this.previewMetric(this.layout().labelSize)).fontWeight(FontWeight.Medium).fontColor('#705645')
        Text(this.card.title).fontSize(this.previewMetric(this.layout().titleSize))
          .fontWeight(FontWeight.Bold).fontColor('#332419').maxLines(this.layout().titleLines).textOverflow({
            overflow: TextOverflow.Ellipsis
          })
      }.width('100%').layoutWeight(1).alignItems(HorizontalAlign.Start)

      if (this.previewSize === '4×4') {
        Column({ space: this.previewMetric(9) }) {
          Text(Math.floor(this.card.completed * 100 / this.card.total).toString() + '%')
            .fontSize(this.previewMetric(this.layout().percentSize)).fontWeight(FontWeight.Medium).fontColor('#A75432')
          this.gauge()
          Row() {
            this.counter()
            Text('剩余 ' + (this.card.total - this.card.completed).toString() + ' 页')
              .fontSize(this.previewMetric(this.layout().remainingSize)).fontColor('#705645')
          }.width('100%').justifyContent(FlexAlign.SpaceBetween).alignItems(VerticalAlign.Bottom)
        }.width('100%').alignItems(HorizontalAlign.Start)
      } else if (this.previewSize === '2×4') {
        Column({ space: this.previewMetric(5) }) {
          Row() {
            this.counter()
            Text(Math.floor(this.card.completed * 100 / this.card.total).toString() + '%')
              .fontSize(this.previewMetric(this.layout().percentSize)).fontWeight(FontWeight.Medium).fontColor('#A75432')
          }.width('100%').justifyContent(FlexAlign.SpaceBetween).alignItems(VerticalAlign.Bottom)
          this.gauge()
        }.width('100%').alignItems(HorizontalAlign.Start)
      } else {
        this.counter()
      }
    }
    .width(this.fillHost ? '100%' : (this.previewSize === '2×2' ? 132 : 285))
    .height(this.fillHost ? '100%' : (this.previewSize === '4×4' ? 293 : 132))
    .padding(this.previewMetric(this.layout().inset))
    .alignItems(HorizontalAlign.Start)
    .onSizeChange((_oldSize: SizeOptions, newSize: SizeOptions) => {
      this.hostWidth = Number(newSize.width);
      this.hostHeight = Number(newSize.height);
    })
    .backgroundColor('#FFF5E8')
    .border({ width: this.previewMetric(1), color: '#EFDCC7' })
    .borderRadius(this.previewMetric(this.previewSize === '2×2' ? 20 : 23))
    .clip(true)
  }
}
