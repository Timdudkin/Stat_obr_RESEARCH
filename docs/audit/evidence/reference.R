options(digits = 16)
a <- c(1,3,7,8,9)
b <- c(1,4,5,8,12)
for (paired in c(FALSE, TRUE)) {
    test <- t.test(b, a, paired = paired)
    print(c(t = unname(test$statistic), df = unname(test$parameter), p = test$p.value, ci = unname(test$conf.int)))
}
print(cor.test(1:4, 2*(1:4), method="spearman", exact=TRUE)$p.value)
print(p.adjust(c(.01,.04,.03,.002),"holm"))
print(p.adjust(c(.01,.04,.03,.002),"BH"))
