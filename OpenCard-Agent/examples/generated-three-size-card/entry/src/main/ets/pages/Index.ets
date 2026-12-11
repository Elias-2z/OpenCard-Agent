@Entry
@Component
struct Index {
  build() {
    Column({ space: 16 }) {
      Text('OpenCard Agent')
        .fontSize(24)
        .fontWeight(FontWeight.Bold)
      Text("\u8bf7\u4ece\u684c\u9762\u7684\u670d\u52a1\u5361\u7247\u5217\u8868\u6dfb\u52a0\u201c\u672c\u5468\u5b66\u4e60\u201d\u5361\u7247\u3002")
        .fontSize(16)
    }
    .justifyContent(FlexAlign.Center)
    .padding(24)
    .width('100%')
    .height('100%')
  }
}
