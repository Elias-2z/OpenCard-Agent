@Entry
@Component
struct Index {
  build() {
    Column({ space: 16 }) {
      Text('OpenCard Agent')
        .fontSize(24)
        .fontWeight(FontWeight.Bold)
      Text('请从桌面的服务卡片列表添加“今日任务”卡片。')
        .fontSize(16)
    }
    .justifyContent(FlexAlign.Center)
    .padding(24)
    .width('100%')
    .height('100%')
  }
}
