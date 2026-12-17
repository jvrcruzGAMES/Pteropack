import { definePterodactylExtension } from '@pterodactyl/sdk';
import { InstalledPackBanner } from './components/InstalledPackBanner';
import { PterounpackerScreen } from './screens/PterounpackerScreen';
import './styles.css';

export default definePterodactylExtension({
  setup({ slots, screens }) {
    screens.register('pterounpacker', PterounpackerScreen);
    slots.register('server.console.before', InstalledPackBanner);
  },
});
