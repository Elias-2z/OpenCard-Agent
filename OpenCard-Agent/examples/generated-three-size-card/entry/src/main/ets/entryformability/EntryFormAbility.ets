import FormExtensionAbility from '@ohos.app.form.FormExtensionAbility';
import formBindingData from '@ohos.app.form.formBindingData';
import formInfo from '@ohos.app.form.formInfo';
import Want from '@ohos.app.ability.Want';

export default class EntryFormAbility extends FormExtensionAbility {
  onAddForm(_want: Want): formBindingData.FormBindingData {
    // The static card owns its fixed text; no remote data or refresh is needed.
    const dimension = _want.parameters?.[formInfo.FormParam.DIMENSION_KEY] as number;
    return formBindingData.createFormBindingData({ dimension: dimension ?? 2 });
  }

  onAcquireFormState(_want: Want): formInfo.FormState {
    return formInfo.FormState.READY;
  }
}
