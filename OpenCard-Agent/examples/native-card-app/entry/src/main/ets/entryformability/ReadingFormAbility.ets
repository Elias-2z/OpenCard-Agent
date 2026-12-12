import Want from '@ohos.app.ability.Want';
import FormExtensionAbility from '@ohos.app.form.FormExtensionAbility';
import formBindingData from '@ohos.app.form.formBindingData';
import formInfo from '@ohos.app.form.formInfo';
import formProvider from '@ohos.app.form.formProvider';
import { forgetTrend, isTrendWidget, loadTrend, rememberTrend, trendBinding } from '../services/TrendWidget';
import { forgetReadingWidget, loadReadingWidget, rememberReadingWidget, saveReadingViewport,
  widgetBinding } from '../services/ReadingWidget';

export default class ReadingFormAbility extends FormExtensionAbility {
  onAddForm(want: Want): formBindingData.FormBindingData {
    if (want.parameters?.[formInfo.FormParam.NAME_KEY] === 'sleep_trend') {
      const trendId = want.parameters?.[formInfo.FormParam.IDENTITY_KEY];
      if (typeof trendId === 'string' && want.parameters?.[formInfo.FormParam.TEMPORARY_KEY] !== true) {
        rememberTrend(this.context, trendId);
      }
      return trendBinding(loadTrend(this.context));
    }
    const requested = want.parameters?.[formInfo.FormParam.DIMENSION_KEY];
    const dimension = typeof requested === 'number' ? requested : formInfo.FormDimension.Dimension_2_2;
    const id = want.parameters?.[formInfo.FormParam.IDENTITY_KEY];
    if (typeof id === 'string') {
      rememberReadingWidget(this.context, id, dimension);
    }
    const width = want.parameters?.[formInfo.FormParam.WIDTH_KEY];
    const height = want.parameters?.[formInfo.FormParam.HEIGHT_KEY];
    const hostWidth = typeof width === 'number' ? width : 0;
    const hostHeight = typeof height === 'number' ? height : 0;
    if (want.parameters?.[formInfo.FormParam.TEMPORARY_KEY] !== true) {
      saveReadingViewport(this.context, dimension, hostWidth, hostHeight);
    }
    return widgetBinding(loadReadingWidget(this.context), dimension, hostWidth, hostHeight);
  }

  onAcquireFormState(_want: Want): formInfo.FormState {
    return formInfo.FormState.READY;
  }

  onUpdateForm(formId: string): void {
    if (isTrendWidget(this.context, formId)) {
      formProvider.updateForm(formId, trendBinding(loadTrend(this.context)))
        .catch(() => { console.warn('Trend widget refresh could not complete.'); });
    }
  }

  onRemoveForm(formId: string): void {
    forgetReadingWidget(this.context, formId);
    forgetTrend(this.context, formId);
  }
}
