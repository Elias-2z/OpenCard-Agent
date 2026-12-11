import { StudioTheme } from '../model/StudioTheme';

@Component
export struct StudioNav {
  @Prop title: string = '';
  @Prop showBack: boolean = true;
  @Prop showRefresh: boolean = false;
  @Prop busy: boolean = false;
  onBack: () => void = () => {};
  onRefresh: () => void = () => {};

  build() {
    Row({ space: 12 }) {
      if (this.showBack) {
        Button({ type: ButtonType.Normal }) {
          Image($r('app.media.studio_back')).width(20).height(20)
        }.width(44).height(44).borderRadius(14).backgroundColor(Color.White)
          .border({ width: 1, color: StudioTheme.border }).accessibilityText('返回上一页')
          .onClick(() => { this.onBack(); })
      } else {
        Row().width(44).height(44)
      }
      Text(this.title).fontSize(20).fontWeight(FontWeight.Bold).fontColor(StudioTheme.ink)
        .layoutWeight(1).textAlign(TextAlign.Center).maxLines(1).textOverflow({ overflow: TextOverflow.Ellipsis })
      if (this.showRefresh) {
        Button({ type: ButtonType.Normal }) {
          if (this.busy) { LoadingProgress().width(20).height(20).color(StudioTheme.accent) }
          else { Image($r('app.media.studio_refresh')).width(20).height(20) }
        }.width(44).height(44).borderRadius(14).backgroundColor(Color.White)
          .border({ width: 1, color: StudioTheme.border }).enabled(!this.busy)
          .accessibilityText(this.busy ? '正在刷新' : '刷新内容').onClick(() => { this.onRefresh(); })
      } else {
        Row().width(44).height(44)
      }
    }.width('100%').constraintSize({ maxWidth: StudioTheme.contentWidth })
      .padding({ left: 16, right: 16, top: 8, bottom: 8 }).alignItems(VerticalAlign.Center)
  }
}

@Component
export struct StudioCardMark {
  build() {
    Stack() {
      Column().width(48).height(59).borderRadius(12).backgroundColor('#FDBE70')
        .rotate({ angle: 16 }).position({ x: 26, y: 5 })
      Column({ space: 6 }) {
        Row().width(20).height(5).borderRadius(3).backgroundColor('#613DEE')
        Row().width(28).height(4).borderRadius(3).backgroundColor('#CFBFFF')
        Row().width(18).height(4).borderRadius(3).backgroundColor('#CFBFFF')
      }.width(52).height(64).alignItems(HorizontalAlign.Start).justifyContent(FlexAlign.Center)
        .padding({ left: 11 }).borderRadius(12).backgroundColor('#FFF8FF')
        .rotate({ angle: -12 }).position({ x: 7, y: 13 })
    }.width(80).height(82).accessibilityLevel('no-hide-descendants')
  }
}

@Component
export struct StudioBanner {
  @Prop title: string = '';
  @Prop subtitle: string = '';

  build() {
    Row({ space: 12 }) {
      Column({ space: 7 }) {
        Text('OpenCard Studio').fontSize(13).fontWeight(FontWeight.Medium).fontColor('#F1E9FF')
        Text(this.title).fontSize(28).fontWeight(FontWeight.Bold).fontColor(Color.White)
        if (this.subtitle.length > 0) { Text(this.subtitle).fontSize(13).fontColor('#F1E9FF').lineHeight(20) }
      }.layoutWeight(1).alignItems(HorizontalAlign.Start)
      StudioCardMark()
    }.width('100%').padding(20).borderRadius(24)
      .linearGradient({ angle: 112, colors: [['#4220B4', 0], ['#6339E9', 0.65], ['#8555F3', 1]] })
  }
}

@Component
export struct StudioNotice {
  @Prop message: string = '';
  @Prop kind: string = 'info';

  build() {
    Row({ space: 10 }) {
      Row().width(4).height(24).borderRadius(2)
        .backgroundColor(this.kind === 'error' ? StudioTheme.error : this.kind === 'success' ? StudioTheme.success : StudioTheme.accent)
      Text(this.message).fontSize(14).lineHeight(21).layoutWeight(1)
        .fontColor(this.kind === 'error' ? StudioTheme.error : this.kind === 'success' ? StudioTheme.success : StudioTheme.secondary)
    }.width('100%').padding(14).borderRadius(14)
      .backgroundColor(this.kind === 'error' ? StudioTheme.errorSoft : this.kind === 'success' ? StudioTheme.successSoft : StudioTheme.accentSoft)
  }
}

@Component
export struct StudioEmpty {
  @Prop title: string = '还没有作品';
  @Prop message: string = '完成第一次生成后，卡片会自动出现在这里。';
  @Prop loading: boolean = false;

  build() {
    Column({ space: 12 }) {
      Column() {
        if (this.loading) { LoadingProgress().width(36).height(36).color(StudioTheme.accent) }
        else { Image($r('app.media.studio_cards')).width(36).height(36) }
      }.width(72).height(72).borderRadius(23).backgroundColor(StudioTheme.accentSoft)
        .justifyContent(FlexAlign.Center)
      Text(this.title).fontSize(18).fontWeight(FontWeight.Bold).fontColor(StudioTheme.ink).textAlign(TextAlign.Center)
      Text(this.message).fontSize(14).lineHeight(22).fontColor(StudioTheme.secondary).textAlign(TextAlign.Center)
    }.width('100%').padding({ top: 28, bottom: 28, left: 20, right: 20 })
      .borderRadius(22).backgroundColor(Color.White).border({ width: 1, color: StudioTheme.border })
  }
}
