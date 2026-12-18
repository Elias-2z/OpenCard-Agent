import { EMPTY_MOBILE_FACE, MobileFace, MobileRow } from '../model/MobileFace';

// Bounded data preview only. The downloaded ArkTS project remains the delivery.
@Component
export struct UniversalPreview {
  @Prop card: MobileFace = EMPTY_MOBILE_FACE;
  private large(): boolean { return this.card.size === '4x4'; }
  private small(): boolean { return this.card.size === '2x2'; }

  @Builder
  private numberBlock() {
    Row({ space: 3 }) {
      Text(this.card.headline).fontSize(this.large() ? 56 : this.small() ? 36 : 40)
        .fontWeight(FontWeight.Bold).fontColor('#9B472B').maxLines(1)
        .minFontSize(20).maxFontSize(this.large() ? 56 : 40)
        .heightAdaptivePolicy(TextHeightAdaptivePolicy.MIN_FONT_SIZE_FIRST)
      Text(this.card.unit).fontSize(14).fontWeight(FontWeight.Medium).fontColor('#382D26').maxLines(1)
    }.width('100%').alignItems(VerticalAlign.Bottom)
  }

  @Builder
  private rows(start: number = 0) {
    Column() {
      ForEach(this.card.rows.slice(start), (row: MobileRow, index: number) => {
        if (index > 0 || this.large()) { Divider().strokeWidth(0.7).color('#E4D6C8') }
        Column({ space: 3 }) {
          Row({ space: 8 }) {
            if (row.label.length > 0) {
              Text(row.label).fontSize(this.small() ? 11 : 13).fontColor('#826B5C')
                .maxLines(2).layoutWeight(1)
            }
            Text(row.value).fontSize(this.small() ? 12 : 14).fontWeight(FontWeight.Medium)
              .fontColor('#382D26').maxLines(2).layoutWeight(1)
          }.width('100%').alignItems(VerticalAlign.Center)
          if (row.detail.length > 0) {
            Text(row.detail).fontSize(11).fontColor('#826B5C').maxLines(2)
          }
        }.width('100%').padding({ top: this.large() ? 10 : 5, bottom: this.large() ? 10 : 5 })
      }, (row: MobileRow, index: number) => index.toString())
    }.width('100%').alignItems(HorizontalAlign.Start)
  }

  @Builder
  private metric() {
    if (this.card.size === '2x4' && this.card.rows.length > 0) {
      Row({ space: 16 }) {
        Column() { this.numberBlock() }.layoutWeight(1)
        Column() { this.rows() }.layoutWeight(1.3)
      }.width('100%').layoutWeight(1).alignItems(VerticalAlign.Center)
    } else {
      Column({ space: 6 }) {
        this.numberBlock()
        if (this.card.subtitle.length > 0) {
          Text(this.card.subtitle).fontSize(12).fontColor('#826B5C').maxLines(2)
        }
      }.width('100%').layoutWeight(1).justifyContent(FlexAlign.Center).alignItems(HorizontalAlign.Start)
      if (this.card.rows.length > 0) { this.rows() }
    }
  }

  @Builder
  private entries() {
    if (this.card.feature && this.card.rows.length > 0) {
      Column({ space: 6 }) {
        Text(this.card.rows[0].label).fontSize(12).fontColor('#826B5C').maxLines(2)
        Text(this.card.rows[0].value).fontSize(this.large() ? 32 : 23).fontWeight(FontWeight.Bold)
          .fontColor('#9B472B').maxLines(2)
        if (this.card.rows[0].detail.length > 0) {
          Text(this.card.rows[0].detail).fontSize(12).fontColor('#826B5C').maxLines(2)
        }
        if (this.card.subtitle.length > 0) {
          Text(this.card.subtitle).fontSize(12).fontColor('#826B5C').maxLines(2)
        }
      }.width('100%').layoutWeight(1).justifyContent(this.small() ? FlexAlign.End : FlexAlign.Center)
        .alignItems(HorizontalAlign.Start)
      if (this.card.rows.length > 1) { this.rows(1) }
    } else {
      if (this.card.subtitle.length > 0) {
        Text(this.card.subtitle).fontSize(11).fontColor('#826B5C').maxLines(2)
      }
      Column() { this.rows() }.width('100%').layoutWeight(1).justifyContent(FlexAlign.Center)
    }
  }

  @Builder
  private progressBlock() {
    Column({ space: this.large() ? 10 : 5 }) {
      if (this.large()) {
        Text(Math.round(this.card.progress! / this.card.total! * 100).toString() + '%')
          .fontSize(48).fontWeight(FontWeight.Bold).fontColor('#9B472B').maxLines(1)
      }
      Text(this.card.headline + ' ' + this.card.unit).fontSize(this.small() ? 19 : 20)
        .fontWeight(FontWeight.Bold).fontColor('#9B472B').maxLines(1)
      if (!this.small()) {
        Progress({ value: this.card.progress!, total: this.card.total!, type: ProgressType.Linear })
          .width('100%').height(8).style({ strokeWidth: 8, enableSmoothEffect: false })
          .color('#A95C35').backgroundColor('#E9DCC9')
      }
    }.width('100%').alignItems(HorizontalAlign.Start)
  }

  @Builder
  private progress() {
    if (this.card.size === '2x4') {
      Row({ space: 18 }) {
        Text(this.card.subtitle).fontSize(17).fontWeight(FontWeight.Bold).fontColor('#382D26')
          .maxLines(3).layoutWeight(1)
        Column() { this.progressBlock() }.layoutWeight(1.2)
      }.width('100%').layoutWeight(1).alignItems(VerticalAlign.Center)
    } else {
      if (this.card.subtitle.length > 0) {
        Text(this.card.subtitle).fontSize(this.large() ? 21 : 14).fontWeight(FontWeight.Medium)
          .fontColor('#382D26').maxLines(2)
      }
      Column() { this.progressBlock() }.width('100%').layoutWeight(1).justifyContent(FlexAlign.Center)
    }
    if (this.card.rows.length > 0) { this.rows() }
  }

  build() {
    Column({ space: this.small() ? 5 : 8 }) {
      Text(this.card.title).fontSize(this.small() ? 13 : 14).fontWeight(FontWeight.Bold)
        .fontColor('#826B5C').maxLines(2).width('100%')
      if (this.card.kind === 'metric') { this.metric() }
      else if (this.card.kind === 'entries') { this.entries() }
      else if (this.card.kind === 'progress') { this.progress() }
    }.width('100%').height('100%').padding(this.small() ? 12 : this.large() ? 20 : 16)
      .alignItems(HorizontalAlign.Start).borderRadius(20).backgroundColor('#FFF8ED').clip(true)
  }
}
