import { CardSize, ReadingCard } from '../model/ReadingCard';

@Component
export struct ReadingPreview {
  @Prop card: ReadingCard = { title: '', completed: 0, total: 1 };
  @Prop previewSize: CardSize = '2×2';
  @Prop fillHost: boolean = false;

  @Builder
  private counter() {
    Text() {
      Span(this.card.completed.toString()).fontSize(
        this.previewSize === '2×2' ? (this.card.total >= 10000 ? 14 : 22) : 25
      )
        .fontWeight(FontWeight.Bold).fontColor('#68371E')
      Span(' / ' + this.card.total.toString() + ' 页').fontSize(13).fontColor('#705645')
    }
  }

  @Builder
  private gauge() {
    Progress({ value: this.card.completed, total: this.card.total, type: ProgressType.Linear })
      .width('100%')
      .style({ strokeWidth: this.previewSize === '4×4' ? 10 : 7, enableSmoothEffect: false })
      .color('#A75432')
      .backgroundColor('#EBD9C7')
  }

  build() {
    Column() {
      Column({ space: 5 }) {
        Text('阅读进度').fontSize(12).fontWeight(FontWeight.Medium).fontColor('#705645')
        Text(this.card.title).fontSize(this.previewSize === '2×2' ? 13 : this.previewSize === '2×4' ? 17 : 24)
          .fontWeight(FontWeight.Bold).fontColor('#332419').maxLines(3).textOverflow({
            overflow: TextOverflow.Ellipsis
          })
      }.width('100%').alignItems(HorizontalAlign.Start)

      if (this.previewSize === '4×4') {
        Column({ space: 9 }) {
          Text(Math.floor(this.card.completed * 100 / this.card.total).toString() + '%')
            .fontSize(55).fontWeight(FontWeight.Medium).fontColor('#A75432')
          this.gauge()
          Row() {
            this.counter()
            Text('剩余 ' + (this.card.total - this.card.completed).toString() + ' 页')
              .fontSize(12).fontColor('#705645')
          }.width('100%').justifyContent(FlexAlign.SpaceBetween).alignItems(VerticalAlign.Bottom)
        }.width('100%').alignItems(HorizontalAlign.Start)
      } else if (this.previewSize === '2×4') {
        Column({ space: 5 }) {
          Row() {
            this.counter()
            Text(Math.floor(this.card.completed * 100 / this.card.total).toString() + '%')
              .fontSize(16).fontWeight(FontWeight.Medium).fontColor('#A75432')
          }.width('100%').justifyContent(FlexAlign.SpaceBetween).alignItems(VerticalAlign.Bottom)
          this.gauge()
        }.width('100%').alignItems(HorizontalAlign.Start)
      } else {
        this.counter()
      }
    }
    .width(this.fillHost ? '100%' : (this.previewSize === '2×2' ? 132 : 285))
    .height(this.fillHost ? '100%' : (this.previewSize === '4×4' ? 293 : 132))
    .padding(this.previewSize === '4×4' ? 18 : 12)
    .alignItems(HorizontalAlign.Start)
    .justifyContent(FlexAlign.SpaceBetween)
    .backgroundColor('#FFF5E8')
    .border({ width: 1, color: '#EFDCC7' })
    .borderRadius(this.previewSize === '2×2' ? 20 : 23)
    .clip(true)
  }
}
