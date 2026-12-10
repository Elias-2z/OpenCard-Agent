import Want from '@ohos.app.ability.Want';
import FormExtensionAbility from '@ohos.app.form.FormExtensionAbility';
import formBindingData from '@ohos.app.form.formBindingData';
import formInfo from '@ohos.app.form.formInfo';
import { forgetReadingWidget, loadReadingWidget, rememberReadingWidget, widgetBinding } from '../services/ReadingWidget';

export default class ReadingFormAbility extends FormExtensionAbility {
  onAddForm(want: Want): formBindingData.FormBindingData {
    const requested = want.parameters?.[formInfo.FormParam.DIMENSION_KEY];
    const dimension = typeof requested === 'number' ? requested : formInfo.FormDimension.Dimension_2_2;
    const id = want.parameters?.[formInfo.FormParam.IDENTITY_KEY];
    if (typeof id === 'string') {
      rememberReadingWidget(this.context, id, dimension);
    }
    return widgetBinding(loadReadingWidget(this.context), dimension);
  }

  onAcquireFormState(_want: Want): formInfo.FormState {
    return formInfo.FormState.READY;
  }

  onRemoveForm(formId: string): void {
    forgetReadingWidget(this.context, formId);
  }
}
