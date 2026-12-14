import json,secrets,os
GW=open('../evidence/A-gw-hostname.txt').read().strip()
sec={'ADMIN_PW':secrets.token_urlsafe(18),'CLIENT_SECRET':secrets.token_urlsafe(24),'ALICE_PW':secrets.token_urlsafe(12),'BOB_PW':secrets.token_urlsafe(12),'GW':GW}
open('secrets.env','w').write(''.join(f"{k}={v}\n" for k,v in sec.items()))
os.chmod('secrets.env',0o600)
def attr(n,perm): return {"name":n,"displayName":"${"+n+"}","permissions":perm}
ub={"view":["admin","user"],"edit":["admin","user"]}
profile={"attributes":[attr("username",ub),attr("email",ub),attr("firstName",ub),attr("lastName",ub),
  {"name":"plan","displayName":"plan","permissions":{"view":["admin"],"edit":["admin"]}}]}
def user(n,pw,plan,grp): return {"username":n,"enabled":True,"email":f"{n}@oidc-lab.invalid","emailVerified":True,"firstName":n.title(),"lastName":"Lab","attributes":{"plan":[plan]},"groups":["/"+grp],"credentials":[{"type":"password","value":pw,"temporary":False}]}
def pm(name,typ,cfg): return {"name":name,"protocol":"openid-connect","protocolMapper":typ,"consentRequired":False,"config":cfg}
realm={"realm":"lab","enabled":True,"sslRequired":"external","accessTokenLifespan":300,"ssoSessionIdleTimeout":1800,"ssoSessionMaxLifespan":36000,
 "groups":[{"name":"staff"},{"name":"dev"}],
 "users":[user("alice",sec['ALICE_PW'],"pro","staff"),user("bob",sec['BOB_PW'],"free","dev")],
 "components":{"org.keycloak.userprofile.UserProfileProvider":[{"providerId":"declarative-user-profile","subComponents":{},"config":{"kc.user.profile.config":[json.dumps(profile)]}}]},
 "clients":[{"clientId":"oidc-lab-alb","name":"oidc-lab-alb","enabled":True,"protocol":"openid-connect","publicClient":False,"secret":sec['CLIENT_SECRET'],
  "standardFlowEnabled":True,"directAccessGrantsEnabled":True,"serviceAccountsEnabled":False,
  "redirectUris":[f"https://{GW}/oauth2/callback"],"webOrigins":[],
  "attributes":{"post.logout.redirect.uris":f"https://{GW}/*","pkce.code.challenge.method":""},
  "protocolMappers":[
   pm("plan","oidc-usermodel-attribute-mapper",{"user.attribute":"plan","claim.name":"plan","jsonType.label":"String","id.token.claim":"true","access.token.claim":"true","userinfo.claim":"true"}),
   pm("groups","oidc-group-membership-mapper",{"claim.name":"groups","full.path":"false","id.token.claim":"true","access.token.claim":"true","userinfo.claim":"true"}),
   pm("aud-api","oidc-audience-mapper",{"included.custom.audience":"oidc-lab-api","id.token.claim":"false","access.token.claim":"true"})]}]}
json.dump(realm,open('realm.json','w'))
os.chmod('realm.json',0o600)
print('built; gw host',GW)
