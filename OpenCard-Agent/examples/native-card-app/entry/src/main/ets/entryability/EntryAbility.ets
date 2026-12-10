import UIAbility from '@ohos.app.ability.UIAbility';
import window from '@ohos.window';
import { bindAuthContext } from '../services/AuthSession';

export default class EntryAbility extends UIAbility {
  onWindowStageCreate(windowStage: window.WindowStage): void {
    bindAuthContext(this.context);
    windowStage.loadContent('pages/Login', (error) => {
      if (error.code) {
        console.error(`OpenCard page load failed: ${error.code}`);
      }
    });
  }
}
