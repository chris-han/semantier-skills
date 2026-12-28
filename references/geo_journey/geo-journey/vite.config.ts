import { previewConfig } from '../shared/config'
import { resolve } from 'node:path'
import { copyFileSync,mkdirSync } from 'node:fs'

const config=previewConfig('geo-journey','desktop/geo-journey')
const native=resolve('../hermes-agent/apps/desktop/src')
config.resolve!.alias={
  ...config.resolve!.alias,
  'geo:chat-composer':resolve(native,'app/contrib/operations-preview-chat-composer.tsx'),
  'geo:registry':resolve(native,'contrib/registry.ts'),
}
config.plugins!.push({
 name:'geo-native-chat-static-routes',
 writeBundle(){
   const dist=resolve('dist/geo-journey-preview')
   // Existing static offline preview server: native General Chat and finite fixture sessions.
   for(const path of ['desktop',...Array.from({length:10},(_,i)=>'desktop/geo-general-'+(i+1))]){
     mkdirSync(resolve(dist,path),{recursive:true})
     copyFileSync(resolve(dist,'index.html'),resolve(dist,path,'index.html'))
   }
 }
})
export default config
