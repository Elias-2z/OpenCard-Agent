import { ReadingPreview } from '../../components/ReadingPreview';
import { CardSize, NEUTRAL_READING_CARD } from '../../model/ReadingCard';

const storage: LocalStorage = new LocalStorage();

@Entry(storage)
@Component
struct ReadingWidgetPage {
  @LocalStorageProp('dimension') private dimension: number = 2;
  @LocalStorageProp('hostWidth') private hostWidth: number = 0;
  @LocalStorageProp('hostHeight') private hostHeight: number = 0;
  @LocalStorageProp('bookTitle') private bookTitle: string = NEUTRAL_READING_CARD.title;
  @LocalStorageProp('completedPages') private completedPages: number = NEUTRAL_READING_CARD.completed;
  @LocalStorageProp('totalPages') private totalPages: number = NEUTRAL_READING_CARD.total;

  private cardSize(): CardSize {
    if (this.dimension === 3) {
      return '2×4';
    }
    return this.dimension === 4 ? '4×4' : '2×2';
  }

  build() {
    Column() {
      ReadingPreview({
        card: { title: this.bookTitle, completed: this.completedPages, total: this.totalPages },
        previewSize: this.cardSize(),
        fillHost: true,
        initialHostWidth: this.hostWidth,
        initialHostHeight: this.hostHeight
      })
    }.width('100%').height('100%')
  }
}
