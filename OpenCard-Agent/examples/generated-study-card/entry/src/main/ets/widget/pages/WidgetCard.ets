@Entry
@Component
struct WidgetCard {
  build() {
    Column({ space: 8 }) {
      Text("\u672c\u5468\u5b66\u4e60")
      .fontSize(16)
      .fontColor($r('app.color.card_title'))
      .textAlign(TextAlign.Start)
      .maxLines(1)
      .width('100%')
      .fontWeight(FontWeight.Bold)
      .textOverflow({ overflow: TextOverflow.Ellipsis })
      Text("\u5b8c\u6210\u6570\u636e\u5e93\u5b9e\u9a8c")
      .fontSize(14)
      .fontColor($r('app.color.card_title'))
      .textAlign(TextAlign.Start)
      .maxLines(2)
      .width('100%')
      Text("\u5468\u4e94 20:00")
      .fontSize(12)
      .fontColor($r('app.color.card_secondary'))
      .textAlign(TextAlign.Start)
      .maxLines(1)
      .width('100%')
      .textOverflow({ overflow: TextOverflow.Ellipsis })
    }
    .alignItems(HorizontalAlign.Start)
    .width('100%')
    .height('100%')
    .justifyContent(FlexAlign.Center)
    .padding(16)
    .backgroundColor($r('app.color.card_background'))
  }
}
