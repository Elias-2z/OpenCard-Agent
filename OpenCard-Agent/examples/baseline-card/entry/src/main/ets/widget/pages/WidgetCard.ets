@Entry
@Component
struct WidgetCard {
  build() {
    Column({ space: 10 }) {
      Text('今日任务')
        .fontSize(18)
        .fontWeight(FontWeight.Bold)
        .fontColor($r('app.color.card_title'))
        .width('100%')
      Text('完成软件工程作业')
        .fontSize(15)
        .fontColor($r('app.color.card_title'))
        .width('100%')
      Text('明天 18:00')
        .fontSize(13)
        .fontColor($r('app.color.card_secondary'))
        .width('100%')
    }
    .alignItems(HorizontalAlign.Start)
    .justifyContent(FlexAlign.Center)
    .padding(16)
    .width('100%')
    .height('100%')
    .backgroundColor($r('app.color.card_background'))
  }
}
