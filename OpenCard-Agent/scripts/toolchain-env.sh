# Source this file from the project root. It changes only the current shell.
OPENCARD_DEVECO_CONTENTS="${OPENCARD_DEVECO_CONTENTS:-/Applications/DevEco-Studio.app/Contents}"
export JAVA_HOME="$OPENCARD_DEVECO_CONTENTS/jbr/Contents/Home"
export OHOS_SDK_HOME="${OPENCARD_SDK_ROOT:-$HOME/Library/OpenHarmony/Sdk}"
export HVIGORW="$OPENCARD_DEVECO_CONTENTS/tools/hvigor/bin/hvigorw"
export PATH="$OPENCARD_DEVECO_CONTENTS/tools/node/bin:$OPENCARD_DEVECO_CONTENTS/tools/ohpm/bin:$OPENCARD_DEVECO_CONTENTS/tools/hvigor/bin:$JAVA_HOME/bin:$OHOS_SDK_HOME/20/toolchains:$PATH"
